import secrets

import bcrypt
from fastapi import Header, HTTPException

from .db import get_conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def issue_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    conn = get_conn()
    try:
        conn.execute("INSERT INTO auth_tokens (token, user_id) VALUES (?, ?)",
                     (token, user_id))
        conn.commit()
    finally:
        conn.close()
    return token


def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录或登录凭证无效")
    token = authorization[len("Bearer "):].strip()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT u.id, u.username, u.backup_email, u.created_at "
            "FROM auth_tokens t JOIN users u ON u.id = t.user_id "
            "WHERE t.token = ?",
            (token,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=401, detail="未登录或登录凭证无效")
    return dict(row)


def get_optional_user(authorization: str | None = Header(default=None)):
    """有有效 token 返回用户，否则返回 None（不抛 401）"""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[len("Bearer "):].strip()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT u.id, u.username, u.backup_email, u.created_at "
            "FROM auth_tokens t JOIN users u ON u.id = t.user_id "
            "WHERE t.token = ?",
            (token,),
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def user_public(user: dict) -> dict:
    return {
        "id": user["id"],
        "username": user["username"],
        "backup_email": user["backup_email"],
    }
