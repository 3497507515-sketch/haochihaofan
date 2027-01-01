"""我想吃 / 投票 / 排期 / 合并采购清单"""
from datetime import date as date_cls, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .auth import get_current_user
from .db import get_conn, get_recipe_by_id
from .pricing import ingredient_cost, load_price_table

router = APIRouter(prefix="/api/families", tags=["family-features"])

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 采购清单里要剔除的“假食材”：原文小标题词 + 家里自来水的说法
SHOPPING_JUNK_NAMES = {
    "工具", "主料", "辅料", "必备", "做法", "步骤", "计算",
    "凉水", "开水", "温水", "热水",
}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_deadline(raw: str) -> str:
    try:
        dt = datetime.fromisoformat(raw.replace("Z", ""))
    except ValueError:
        raise HTTPException(status_code=400, detail="截止时间格式不对，用 YYYY-MM-DD HH:MM:SS 或 ISO 格式")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def get_family_or_404(conn, family_id: int):
    row = conn.execute("SELECT * FROM families WHERE id = ?", (family_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="家庭不存在")
    return row


def require_member(conn, family_id: int, user_id: int):
    row = conn.execute(
        "SELECT role FROM family_members WHERE family_id = ? AND user_id = ?",
        (family_id, user_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=403, detail="你不是这个家庭的成员")
    return row["role"]


def require_creator(conn, family_id: int, user_id: int):
    family = get_family_or_404(conn, family_id)
    if family["creator_id"] != user_id:
        raise HTTPException(status_code=403, detail="只有创建者能操作")
    return family


class WantToEatBody(BaseModel):
    recipe_id: str


@router.post("/{family_id}/want-to-eat")
def add_want_to_eat(family_id: int, body: WantToEatBody,
                    user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        recipe = get_recipe_by_id(body.recipe_id)
        if recipe is None:
            raise HTTPException(status_code=404, detail="菜谱不存在")
        dup = conn.execute(
            "SELECT id FROM want_to_eat WHERE family_id = ? AND user_id = ? AND recipe_id = ?",
            (family_id, user["id"], body.recipe_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="你已经发过这道菜了")
        deadline = (datetime.now() + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            "INSERT INTO want_to_eat (family_id, recipe_id, user_id, deadline) "
            "VALUES (?, ?, ?, ?)",
            (family_id, body.recipe_id, user["id"], deadline),
        )
        conn.commit()
        return {
            "item": {
                "id": cur.lastrowid,
                "recipe_id": body.recipe_id,
                "recipe_name": recipe["name"],
                "user_id": user["id"],
                "username": user["username"],
                "deadline": deadline,
            }
        }
    finally:
        conn.close()


@router.get("/{family_id}/want-to-eat")
def list_want_to_eat(family_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        rows = conn.execute(
            "SELECT w.id, w.recipe_id, w.user_id, u.username, w.deadline, w.created_at "
            "FROM want_to_eat w JOIN users u ON u.id = w.user_id "
            "WHERE w.family_id = ? ORDER BY w.created_at DESC, w.id DESC",
            (family_id,),
        ).fetchall()
        items = []
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for row in rows:
            voters = conn.execute(
                "SELECT v.user_id, u.username FROM votes v JOIN users u ON u.id = v.user_id "
                "WHERE v.item_id = ? ORDER BY v.created_at",
                (row["id"],),
            ).fetchall()
            recipe = conn.execute("SELECT name FROM recipes WHERE id = ?",
                                  (row["recipe_id"],)).fetchone()
            scheduled = [r[0] for r in conn.execute(
                "SELECT DISTINCT date FROM menu WHERE item_id = ? ORDER BY date",
                (row["id"],))]
            items.append({
                "id": row["id"],
                "recipe_id": row["recipe_id"],
                "recipe_name": recipe["name"] if recipe else None,
                "user_id": row["user_id"],
                "username": row["username"],
                "deadline": row["deadline"],
                "created_at": row["created_at"],
                "vote_count": len(voters),
                "voters": [{"user_id": v["user_id"], "username": v["username"]}
                           for v in voters],
                "my_voted": any(v["user_id"] == user["id"] for v in voters),
                "can_vote": now <= row["deadline"],
                "scheduled_dates": scheduled,
            })
        return {"items": items}
    finally:
        conn.close()


@router.delete("/{family_id}/want-to-eat/{item_id}")
def delete_want_to_eat(family_id: int, item_id: int,
                       user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        item = get_item_or_404(conn, family_id, item_id)
        family = get_family_or_404(conn, family_id)
        if user["id"] != item["user_id"] and user["id"] != family["creator_id"]:
            raise HTTPException(status_code=403, detail="只有发帖人或家庭创建者能删除")
        dates = [r[0] for r in conn.execute(
            "SELECT DISTINCT date FROM menu WHERE item_id = ? ORDER BY date",
            (item_id,))]
        recipe = conn.execute("SELECT name FROM recipes WHERE id = ?",
                              (item["recipe_id"],)).fetchone()
        conn.execute("DELETE FROM votes WHERE item_id = ?", (item_id,))
        conn.execute("DELETE FROM menu WHERE item_id = ? AND family_id = ?",
                     (item_id, family_id))
        conn.execute("DELETE FROM want_to_eat WHERE id = ?", (item_id,))
        conn.commit()
        return {
            "deleted": item_id,
            "recipe_name": recipe["name"] if recipe else None,
            "scheduled_dates": dates,
        }
    finally:
        conn.close()


def get_item_or_404(conn, family_id: int, item_id: int):
    item = conn.execute(
        "SELECT * FROM want_to_eat WHERE id = ? AND family_id = ?",
        (item_id, family_id),
    ).fetchone()
    if item is None:
        raise HTTPException(status_code=404, detail="这条“我想吃”不存在")
    return item


@router.post("/{family_id}/want-to-eat/{item_id}/vote")
def vote(family_id: int, item_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        item = get_item_or_404(conn, family_id, item_id)
        if now_str() > item["deadline"]:
            raise HTTPException(status_code=403, detail="投票已截止")
        dup = conn.execute(
            "SELECT id FROM votes WHERE item_id = ? AND user_id = ?",
            (item_id, user["id"]),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="你已经投过票了")
        conn.execute("INSERT INTO votes (item_id, user_id) VALUES (?, ?)",
                     (item_id, user["id"]))
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM votes WHERE item_id = ?",
                             (item_id,)).fetchone()[0]
        return {"vote_count": count}
    finally:
        conn.close()


@router.post("/{family_id}/want-to-eat/{item_id}/vote/cancel")
def cancel_vote(family_id: int, item_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        get_item_or_404(conn, family_id, item_id)
        existing = conn.execute(
            "SELECT id FROM votes WHERE item_id = ? AND user_id = ?",
            (item_id, user["id"]),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=400, detail="你还没有投票")
        conn.execute("DELETE FROM votes WHERE id = ?", (existing["id"],))
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM votes WHERE item_id = ?",
                             (item_id,)).fetchone()[0]
        return {"vote_count": count}
    finally:
        conn.close()


class DeadlineBody(BaseModel):
    deadline: str


@router.post("/{family_id}/want-to-eat/{item_id}/deadline")
def set_deadline(family_id: int, item_id: int, body: DeadlineBody,
                 user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_creator(conn, family_id, user["id"])
        get_item_or_404(conn, family_id, item_id)
        deadline = normalize_deadline(body.deadline)
        conn.execute("UPDATE want_to_eat SET deadline = ? WHERE id = ?",
                     (deadline, item_id))
        conn.commit()
        return {"id": item_id, "deadline": deadline}
    finally:
        conn.close()


class MenuBody(BaseModel):
    item_id: int
    date: str


@router.post("/{family_id}/menu")
def schedule_menu(family_id: int, body: MenuBody,
                  user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_creator(conn, family_id, user["id"])
        try:
            date_cls.fromisoformat(body.date)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式不对，用 YYYY-MM-DD")
        item = get_item_or_404(conn, family_id, body.item_id)
        dup = conn.execute(
            "SELECT id FROM menu WHERE family_id = ? AND date = ? AND recipe_id = ?",
            (family_id, body.date, item["recipe_id"]),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="这道菜这一天已经排过了")
        ip = conn.execute("SELECT name FROM recipes WHERE id = ?",
                          (item["recipe_id"],)).fetchone()
        cur = conn.execute(
            "INSERT INTO menu (family_id, item_id, recipe_id, date) VALUES (?, ?, ?, ?)",
            (family_id, body.item_id, item["recipe_id"], body.date),
        )
        conn.commit()
        return {"menu": {"id": cur.lastrowid, "date": body.date,
                         "item_id": body.item_id,
                         "recipe_id": item["recipe_id"],
                         "recipe_name": ip["name"] if ip else None}}
    finally:
        conn.close()


@router.delete("/{family_id}/menu/{menu_id}")
def cancel_menu(family_id: int, menu_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_creator(conn, family_id, user["id"])
        row = conn.execute("SELECT id FROM menu WHERE id = ? AND family_id = ?",
                           (menu_id, family_id)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="这条排期不存在")
        conn.execute("DELETE FROM menu WHERE id = ?", (menu_id,))
        conn.commit()
        return {"message": "已取消排期"}
    finally:
        conn.close()


@router.get("/{family_id}/menu")
def week_menu(family_id: int, week: str = Query(..., description="周内任意一天 YYYY-MM-DD"),
              user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        try:
            anchor = date_cls.fromisoformat(week)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式不对，用 YYYY-MM-DD")
        monday = anchor - timedelta(days=anchor.weekday())
        days = []
        for i in range(7):
            d = monday + timedelta(days=i)
            dstr = d.isoformat()
            dishes = conn.execute(
                "SELECT m.id AS menu_id, m.item_id, m.recipe_id, r.name AS recipe_name "
                "FROM menu m LEFT JOIN recipes r ON r.id = m.recipe_id "
                "WHERE m.family_id = ? AND m.date = ? ORDER BY m.id",
                (family_id, dstr),
            ).fetchall()
            days.append({
                "date": dstr,
                "weekday": WEEKDAY_CN[i],
                "dishes": [dict(x) for x in dishes],
            })
        return {"week_start": monday.isoformat(), "days": days}
    finally:
        conn.close()


@router.get("/{family_id}/shopping-list")
def shopping_list(family_id: int, date: str = Query(..., description="YYYY-MM-DD"),
                  user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        require_member(conn, family_id, user["id"])
        try:
            date_cls.fromisoformat(date)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式不对，用 YYYY-MM-DD")
        rows = conn.execute(
            "SELECT m.recipe_id, r.name AS recipe_name FROM menu m "
            "LEFT JOIN recipes r ON r.id = m.recipe_id "
            "WHERE m.family_id = ? AND m.date = ? ORDER BY m.id",
            (family_id, date),
        ).fetchall()
        merged = {}
        dishes = []
        for row in rows:
            dishes.append(row["recipe_name"])
            recipe = get_recipe_by_id(row["recipe_id"])
            if recipe is None:
                continue
            is_video = recipe.get("source") == "cook"
            for ing in recipe["ingredients"]:
                if ing["name"].strip() in SHOPPING_JUNK_NAMES:
                    continue
                key = (ing["name"], ing["unit"])
                if key not in merged:
                    merged[key] = {"name": ing["name"], "unit": ing["unit"],
                                   "amount": None, "dishes": [], "video": False}
                entry = merged[key]
                if ing["amount_per_serving"] is not None:
                    base = entry["amount"] or 0
                    entry["amount"] = round(base + ing["amount_per_serving"], 2)
                if is_video:
                    entry["video"] = True
                if row["recipe_name"] not in entry["dishes"]:
                    entry["dishes"].append(row["recipe_name"])
        # 当天合计：已计价食材求和；没用量/没价/单位换算不了的列入 unpriced
        prices = load_price_table()["prices"]
        total = 0.0
        unpriced = []
        for entry in merged.values():
            if entry["amount"] is None:
                if not entry["video"]:
                    unpriced.append(entry["name"])
                continue
            cost = ingredient_cost(entry["name"], entry["amount"],
                                   entry["unit"], prices)
            if cost is None:
                if not entry["video"]:
                    unpriced.append(entry["name"])
            else:
                total += cost
        cost_summary = {"total": round(total, 2), "unpriced": unpriced}
        return {"date": date, "dishes": dishes, "items": list(merged.values()),
                "cost": cost_summary}
    finally:
        conn.close()
