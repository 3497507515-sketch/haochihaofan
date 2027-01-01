"""收藏 / 历史 / 隐藏食材厨具"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .auth import get_current_user
from .db import get_conn, get_recipe_by_id
from .search import recipe_hidden

router = APIRouter(prefix="/api", tags=["user-items"])

CARD_FIELDS = ("id", "name", "category", "difficulty", "time_minutes",
               "calories", "taste_tags", "source")


def load_hidden(conn, user_id: int):
    """返回 (隐藏食材词列表, 隐藏厨具集合)"""
    ing, tools = [], set()
    for row in conn.execute(
            "SELECT kind, name FROM hidden_items WHERE user_id = ?", (user_id,)):
        if row["kind"] == "ingredient":
            ing.append(row["name"])
        else:
            tools.add(row["name"])
    return ing, tools


def card(recipe: dict) -> dict:
    return {k: recipe.get(k) for k in CARD_FIELDS}


# ---------- 隐藏食材/厨具 ----------

class HiddenBody(BaseModel):
    kind: str
    name: str


@router.get("/hidden-items")
def list_hidden(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        ing, tools = [], []
        for row in conn.execute(
                "SELECT kind, name FROM hidden_items WHERE user_id = ? ORDER BY name",
                (user["id"],)):
            (ing if row["kind"] == "ingredient" else tools).append(row["name"])
        return {"ingredients": ing, "tools": tools}
    finally:
        conn.close()


@router.post("/hidden-items")
def add_hidden(body: HiddenBody, user: dict = Depends(get_current_user)):
    if body.kind not in ("ingredient", "tool"):
        raise HTTPException(status_code=400, detail="kind 只能是 ingredient 或 tool")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="name 不能为空")
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO hidden_items (user_id, kind, name) VALUES (?, ?, ?)",
            (user["id"], body.kind, name))
        conn.commit()
        return {"kind": body.kind, "name": name, "hidden": True}
    finally:
        conn.close()


@router.delete("/hidden-items")
def remove_hidden(body: HiddenBody, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        conn.execute(
            "DELETE FROM hidden_items WHERE user_id = ? AND kind = ? AND name = ?",
            (user["id"], body.kind, body.name.strip()))
        conn.commit()
        return {"kind": body.kind, "name": body.name.strip(), "hidden": False}
    finally:
        conn.close()


# ---------- 收藏 ----------

@router.post("/favorites/{recipe_id}")
def add_favorite(recipe_id: str, user: dict = Depends(get_current_user)):
    if get_recipe_by_id(recipe_id) is None:
        raise HTTPException(status_code=404, detail="菜谱不存在")
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO favorites (user_id, recipe_id) VALUES (?, ?)",
            (user["id"], recipe_id))
        conn.commit()
        return {"recipe_id": recipe_id, "favorited": True}
    finally:
        conn.close()


@router.delete("/favorites/{recipe_id}")
def remove_favorite(recipe_id: str, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        conn.execute(
            "DELETE FROM favorites WHERE user_id = ? AND recipe_id = ?",
            (user["id"], recipe_id))
        conn.commit()
        return {"recipe_id": recipe_id, "favorited": False}
    finally:
        conn.close()


@router.get("/favorites")
def list_favorites(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT recipe_id, created_at FROM favorites WHERE user_id = ? "
            "ORDER BY created_at DESC, id DESC", (user["id"],)).fetchall()
        items = []
        for row in rows:
            recipe = get_recipe_by_id(row["recipe_id"])
            if recipe is None:
                continue
            item = card(recipe)
            item["created_at"] = row["created_at"]
            items.append(item)
        return {"items": items}
    finally:
        conn.close()


# ---------- 历史 ----------

@router.get("/history")
def list_history(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT recipe_id, viewed_at FROM history WHERE user_id = ? "
            "ORDER BY viewed_at DESC, id DESC LIMIT 50", (user["id"],)).fetchall()
        items = []
        for row in rows:
            recipe = get_recipe_by_id(row["recipe_id"])
            if recipe is None:
                continue
            item = card(recipe)
            item["viewed_at"] = row["viewed_at"]
            items.append(item)
        return {"items": items}
    finally:
        conn.close()


@router.delete("/history")
def clear_history(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM history WHERE user_id = ?", (user["id"],))
        conn.commit()
        return {"cleared": True}
    finally:
        conn.close()


def record_history(conn, user_id: int, recipe_id: str) -> None:
    conn.execute(
        "INSERT INTO history (user_id, recipe_id, viewed_at) "
        "VALUES (?, ?, datetime('now', 'localtime')) "
        "ON CONFLICT(user_id, recipe_id) DO UPDATE SET viewed_at = excluded.viewed_at",
        (user_id, recipe_id))
    conn.commit()


def is_favorited(conn, user_id: int, recipe_id: str) -> bool:
    return conn.execute(
        "SELECT id FROM favorites WHERE user_id = ? AND recipe_id = ?",
        (user_id, recipe_id)).fetchone() is not None
