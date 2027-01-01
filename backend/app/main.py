import os
import random
import secrets
import string

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .auth import (get_current_user, get_optional_user, hash_password,
                   issue_token, user_public, verify_password)
from .db import (get_all_recipes, get_conn, get_nutrition_by_recipe_id,
                 get_recipe_by_id, init_db)
from .family_features import router as family_features_router
from .health import recipe_search_router, router as health_router
from .ingredient_categories import build_ingredient_categories, build_tools
from .pricing import compute_cost, has_amounts, load_pick_tips, load_price_table
from .search import recipe_hidden, search_recipes
from .user_items import (is_favorited, load_hidden, record_history,
                         router as user_items_router)

app = FastAPI(title="好好吃饭 API")
app.include_router(family_features_router)
app.include_router(user_items_router)
app.include_router(recipe_search_router)
app.include_router(health_router)

# 允许的跨域来源：本地开发默认两枚；部署到云服务器后用环境变量追加，
# 例如 CORS_ORIGINS="https://haochi-haofan-nkh451tm3nk.qoder.zone"
_default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_extra = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
allow_origins = _default_origins + _extra

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


@app.get("/")
def root():
    return {"message": "好好吃饭 API 正常"}


# ---------------- 账号 ----------------

class RegisterBody(BaseModel):
    username: str
    password: str
    backup_email: str | None = None


class LoginBody(BaseModel):
    username: str
    password: str


@app.post("/api/auth/register")
def register(body: RegisterBody):
    username = body.username.strip()
    if not (2 <= len(username) <= 20):
        raise HTTPException(status_code=400, detail="用户名长度需在 2-20 个字符之间")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少 6 位")
    conn = get_conn()
    try:
        exists = conn.execute("SELECT id FROM users WHERE username = ?",
                              (username,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="用户名已存在")
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, backup_email) VALUES (?, ?, ?)",
            (username, hash_password(body.password), (body.backup_email or "").strip() or None),
        )
        conn.commit()
        user_id = cur.lastrowid
        row = conn.execute("SELECT id, username, backup_email, created_at "
                           "FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    return {"user": dict(row)}


@app.post("/api/auth/login")
def login(body: LoginBody):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?",
                           (body.username.strip(),)).fetchone()
    finally:
        conn.close()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = issue_token(row["id"])
    return {"token": token, "user": user_public(dict(row))}


@app.get("/api/auth/me")
def me(user: dict = Depends(get_current_user)):
    return {"user": user_public(user)}


# ---------------- 家庭 ----------------

class JoinBody(BaseModel):
    invite_code: str


class FamilyCreateBody(BaseModel):
    name: str | None = None


INVITE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def generate_invite_code(conn) -> str:
    while True:
        code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(6))
        if conn.execute("SELECT id FROM families WHERE invite_code = ?",
                        (code,)).fetchone() is None:
            return code


@app.post("/api/families")
def create_family(body: FamilyCreateBody | None = None,
                  user: dict = Depends(get_current_user)):
    name = (body.name or "").strip() if body else ""
    if not name:
        name = f"{user['username']}的家"
    conn = get_conn()
    try:
        code = generate_invite_code(conn)
        cur = conn.execute(
            "INSERT INTO families (invite_code, creator_id, name) VALUES (?, ?, ?)",
            (code, user["id"], name),
        )
        family_id = cur.lastrowid
        conn.execute(
            "INSERT INTO family_members (family_id, user_id, role) VALUES (?, ?, 'creator')",
            (family_id, user["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"family": {"id": family_id, "invite_code": code,
                       "creator_id": user["id"], "name": name}}


@app.post("/api/families/join")
def join_family(body: JoinBody, user: dict = Depends(get_current_user)):
    code = body.invite_code.strip().upper()
    conn = get_conn()
    try:
        family = conn.execute("SELECT * FROM families WHERE invite_code = ?",
                              (code,)).fetchone()
        if family is None:
            raise HTTPException(status_code=404, detail="邀请码错误，找不到对应的家庭")
        exists = conn.execute(
            "SELECT id FROM family_members WHERE family_id = ? AND user_id = ?",
            (family["id"], user["id"]),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="你已经在这个家庭里了")
        conn.execute(
            "INSERT INTO family_members (family_id, user_id, role) VALUES (?, ?, 'member')",
            (family["id"], user["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    return {"family": {"id": family["id"], "invite_code": family["invite_code"],
                       "creator_id": family["creator_id"]}}


@app.get("/api/families/mine")
def my_families(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT f.id, f.name, f.invite_code, f.creator_id, m.role AS my_role "
            "FROM families f JOIN family_members m ON m.family_id = f.id "
            "WHERE m.user_id = ? ORDER BY f.id",
            (user["id"],),
        ).fetchall()
        result = []
        for row in rows:
            members = conn.execute(
                "SELECT fm.user_id, u.username, fm.role, fm.joined_at "
                "FROM family_members fm JOIN users u ON u.id = fm.user_id "
                "WHERE fm.family_id = ? ORDER BY fm.joined_at",
                (row["id"],),
            ).fetchall()
            result.append({
                "id": row["id"],
                "name": row["name"],
                "invite_code": row["invite_code"],
                "creator_id": row["creator_id"],
                "my_role": row["my_role"],
                "members": [dict(m) for m in members],
            })
    finally:
        conn.close()
    return {"families": result}


@app.delete("/api/families/{family_id}/members/{member_user_id}")
def remove_member(family_id: int, member_user_id: int,
                  user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        family = conn.execute("SELECT * FROM families WHERE id = ?",
                              (family_id,)).fetchone()
        if family is None:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if family["creator_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="只有创建者能移除成员")
        if member_user_id == user["id"]:
            raise HTTPException(status_code=400, detail="创建者不能移除自己")
        target = conn.execute(
            "SELECT id FROM family_members WHERE family_id = ? AND user_id = ?",
            (family_id, member_user_id),
        ).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail="该用户不在此家庭中")
        conn.execute("DELETE FROM family_members WHERE id = ?", (target["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"message": "已移除"}


# ---------------- 搜菜 ----------------

def split_terms(raw: list[str]) -> list[str]:
    """支持重复参数和逗号/顿号分隔"""
    terms = []
    for item in raw:
        for part in item.replace("，", ",").replace("、", ",").split(","):
            part = part.strip()
            if part:
                terms.append(part)
    return terms


@app.get("/api/ingredients")
def ingredients():
    return build_ingredient_categories(get_all_recipes())


@app.get("/api/tools")
def tools():
    return {"items": build_tools(get_all_recipes())}


@app.get("/api/search")
def search(
    ingredient: str = Query(..., description="想用的食材，逗号分隔多个"),
    exclude: list[str] = Query(default=[], description="不想用的食材"),
    taste: str | None = Query(default=None, description="口味"),
    difficulty: int | None = Query(default=None, ge=1, le=5, description="难度"),
    max_time: int | None = Query(default=None, gt=0, description="最长用时（分钟）"),
    tools: list[str] = Query(default=[], description="选中的厨具"),
    authorization: str | None = Header(default=None),
):
    have_terms = split_terms([ingredient])
    exclude_terms = split_terms(exclude)
    tool_terms = split_terms(tools)
    hidden = None
    user = get_optional_user(authorization)
    if user is not None:
        conn = get_conn()
        try:
            hidden = load_hidden(conn, user["id"])
        finally:
            conn.close()
    results = search_recipes(
        get_all_recipes(), have_terms, exclude_terms, taste, difficulty,
        max_time, hidden=hidden, required_tools=tool_terms
    )
    return {
        "query": {
            "ingredient": have_terms,
            "exclude": exclude_terms,
            "taste": taste,
            "difficulty": difficulty,
            "max_time": max_time,
        },
        "total": len(results),
        "can_make": [r for r in results if r["match_type"] == "can_make"],
        "almost": [r for r in results if r["match_type"] == "almost"],
    }


@app.get("/api/recipes/{recipe_id}")
def recipe_detail(recipe_id: str, authorization: str | None = Header(default=None)):
    recipe = get_recipe_by_id(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="菜谱不存在")
    table = load_price_table()
    if has_amounts(recipe["ingredients"]):
        recipe["cost"] = compute_cost(recipe["ingredients"], 1, table)
    else:
        recipe["cost"] = None
    recipe["nutrition"] = get_nutrition_by_recipe_id(recipe_id)
    tips = load_pick_tips()
    recipe["pick_tips"] = {
        ing["name"]: tips[ing["name"]]
        for ing in recipe["ingredients"] if ing["name"] in tips
    }
    user = get_optional_user(authorization)
    if user is not None:
        conn = get_conn()
        try:
            record_history(conn, user["id"], recipe_id)
            recipe["favorited"] = is_favorited(conn, user["id"], recipe_id)
        finally:
            conn.close()
    return recipe


@app.get("/api/prices")
def prices():
    return load_price_table()


VALID_TASTES = ("辣", "酸", "甜", "咸鲜", "清淡", "重口")


@app.get("/api/random")
def random_recipes(
    taste: str | None = Query(default=None, description="口味标签，六选一"),
    count: int = Query(default=5, description="数量，1-10"),
    authorization: str | None = Header(default=None),
):
    if count < 1 or count > 10:
        raise HTTPException(status_code=400, detail="count 需在 1-10 之间")
    if taste is not None and taste not in VALID_TASTES:
        raise HTTPException(status_code=400,
                            detail=f"taste 只能是：{'、'.join(VALID_TASTES)}")
    pool = get_all_recipes()
    if taste:
        pool = [r for r in pool if taste in (r.get("taste_tags") or [])]
    user = get_optional_user(authorization)
    if user is not None:
        conn = get_conn()
        try:
            hidden_ing, hidden_tools = load_hidden(conn, user["id"])
        finally:
            conn.close()
        if hidden_ing or hidden_tools:
            pool = [r for r in pool if not recipe_hidden(r, hidden_ing, hidden_tools)]
    picked = random.sample(pool, min(count, len(pool)))
    return {
        "taste": taste,
        "count": count,
        "total_matched": len(pool),
        "recipes": [
            {k: r[k] for k in ("id", "name", "category", "difficulty",
                               "time_minutes", "taste_tags", "source")}
            for r in picked
        ],
    }
