import json
import random
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .auth import get_current_user
from .db import get_conn
from .search import recipe_hidden
from .user_items import load_hidden

router = APIRouter(prefix="/api/health", tags=["health"])
recipe_search_router = APIRouter(tags=["health"])

ACTIVITY_FACTORS = {"久坐": 1.2, "轻度": 1.375, "中度": 1.55, "高度": 1.725}
GOALS = ("减脂", "增肌", "保持")
FAT_LOSS_EXCLUDE_KEYWORDS = ("猪油", "猪蹄", "披萨", "肥肠", "扣肉")
PLAN_MEAL_TYPES = ("早餐", "午餐", "晚餐")
LOG_MEAL_TYPES = ("早餐", "午餐", "晚餐", "加餐")
MEAL_RANGES = {
    "早餐": (300, 500), "午餐": (500, 700),
    "晚餐": (400, 600), "加餐": (100, 300),
}
PLAN_MEAL_RATIOS = {"早餐": 0.25, "午餐": 0.40, "晚餐": 0.35}
PLAN_RANGE_MIN = 7
VALID_TASTES = ("辣", "酸", "甜", "咸鲜", "清淡", "重口")


class ProfileBody(BaseModel):
    sex: str
    birth_year: int
    height_cm: float
    weight_kg: float
    activity_level: str
    body_fat_pct: float | None = None
    waist_cm: float | None = None
    goal: str
    target_weight_kg: float | None = None
    target_date: str | None = None


class PlanBody(BaseModel):
    goal_type: str
    target_weight_kg: float | None = None
    weeks: int = 4


class RecordBody(BaseModel):
    date: str | None = None
    weight_kg: float
    body_fat_pct: float | None = None
    waist_cm: float | None = None
    note: str | None = None


class FoodLogBody(BaseModel):
    date: str | None = None
    meal_type: str
    recipe_id: str | None = None
    food_name: str | None = None
    servings: float = 1
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None


def round_int(value: float) -> int:
    return int(value + 0.5)


def calculate_health(profile: dict) -> dict:
    age = date.today().year - profile["birth_year"]
    sex_offset = 5 if profile["sex"] == "男" else -161
    bmr = (10 * profile["weight_kg"] + 6.25 * profile["height_cm"]
           - 5 * age + sex_offset)
    tdee = bmr * ACTIVITY_FACTORS[profile["activity_level"]]
    goal = profile["goal"]
    target = tdee + (-400 if goal == "减脂" else 300 if goal == "增肌" else 0)
    minimum = 1500 if profile["sex"] == "男" else 1200
    adjusted = target < minimum
    if adjusted:
        target = minimum
    protein_factor = 1.2 if goal == "减脂" else 1.6 if goal == "增肌" else 1.0
    protein = profile["weight_kg"] * protein_factor
    fat = target * 0.25 / 9
    carbs = (target - protein * 4 - fat * 9) / 4
    height_m = profile["height_cm"] / 100
    bmi = profile["weight_kg"] / (height_m * height_m)
    category = "偏瘦" if bmi < 18.5 else "正常" if bmi < 24 else "超重" if bmi < 28 else "肥胖"
    return {
        "bmi": round(bmi, 1),
        "bmi_category": category,
        "bmr": round_int(bmr),
        "tdee": round_int(tdee),
        "target_calories": round_int(target),
        "protein_g": round_int(protein),
        "carbs_g": round_int(carbs),
        "fat_g": round_int(fat),
        "adjustment_note": "已按最低值调整" if adjusted else None,
    }


def get_profile(conn, user_id: int):
    row = conn.execute("SELECT * FROM body_profiles WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def require_profile(conn, user_id: int) -> dict:
    profile = get_profile(conn, user_id)
    if profile is None:
        raise HTTPException(status_code=400, detail="请先填写身体档案")
    return profile


def parse_day(raw: str | None, field: str = "date") -> str:
    if raw is None or not str(raw).strip():
        return date.today().isoformat()
    try:
        return date.fromisoformat(str(raw).strip()).isoformat()
    except ValueError:
        raise HTTPException(status_code=400,
                            detail=f"{field} 格式不对，用 YYYY-MM-DD")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def round2(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def totals_from_rows(rows) -> dict:
    result = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
    for row in rows:
        for key in result:
            value = row[key]
            if value is not None:
                result[key] += value
    return {key: round(value, 2) for key, value in result.items()}


def daily_totals(conn, user_id: int, day: str) -> dict:
    rows = conn.execute(
        "SELECT calories, protein_g, carbs_g, fat_g FROM food_logs "
        "WHERE user_id = ? AND date = ?", (user_id, day)).fetchall()
    return totals_from_rows(rows)


def body_record(row) -> dict:
    return {
        "id": row["id"],
        "date": row["date"],
        "weight_kg": row["weight_kg"],
        "body_fat_pct": row["body_fat_pct"],
        "waist_cm": row["waist_cm"],
        "note": row["note"],
        "created_at": row["created_at"],
    }


def food_log(row) -> dict:
    return {
        "id": row["id"],
        "date": row["date"],
        "meal_type": row["meal_type"],
        "recipe_id": row["recipe_id"],
        "food_name": row["food_name"],
        "servings": row["servings"],
        "calories": row["calories"],
        "protein_g": row["protein_g"],
        "carbs_g": row["carbs_g"],
        "fat_g": row["fat_g"],
        "created_at": row["created_at"],
    }


def plan_meal_pool(known: list[dict], meal_type: str,
                   daily_calories: float) -> tuple[list[dict], float]:
    center = daily_calories * PLAN_MEAL_RATIOS[meal_type]
    half = 0.25
    for _ in range(4):
        low, high = center * (1 - half), center * (1 + half)
        inside = [r for r in known if low <= r["calories"] <= high]
        if len(inside) >= PLAN_RANGE_MIN:
            return inside, center
        half += 0.10
    closest = sorted(known, key=lambda r: (abs(r["calories"] - center), r["id"]))
    return closest[:PLAN_RANGE_MIN], center


def recipe_pool(conn, goal_type: str, meal_type: str,
                daily_calories: float) -> list[dict]:
    rows = conn.execute(
        "SELECT r.id, r.name, n.calories, n.protein_g, n.carbs_g, n.fat_g "
        "FROM recipes r JOIN nutrition n ON n.recipe_id = r.id "
        "WHERE n.calories IS NOT NULL "
        "AND (r.category IS NULL OR r.category NOT IN ('甜品', '饮料')) "
        "AND r.name NOT IN ('蔗糖糖浆', '杨枝甘露', '速冻汤圆')"
    ).fetchall()
    known = [dict(row) for row in rows]
    if goal_type == "减脂":
        known = [recipe for recipe in known
                 if not any(k in recipe["name"] for k in FAT_LOSS_EXCLUDE_KEYWORDS)]
    band, center = plan_meal_pool(known, meal_type, daily_calories)
    if goal_type == "减脂":
        key = lambda r: (abs(r["calories"] - center),
                         -(r["protein_g"] or 0), r["id"])
    elif goal_type == "增肌":
        key = lambda r: (r["protein_g"] is not None, r["protein_g"] or 0,
                         -abs(r["calories"] - center), r["id"])
    else:
        key = lambda r: (abs(r["calories"] - center), r["id"])
    preferred = sorted(band, key=key, reverse=goal_type == "增肌")
    fallback = sorted(known, key=key, reverse=goal_type == "增肌")
    result = []
    seen = set()
    for recipe in preferred + fallback:
        if recipe["id"] not in seen:
            seen.add(recipe["id"])
            result.append(recipe)
    return result


def generate_meal_rows(conn, goal_type: str, daily_calories: float) -> list[tuple]:
    pools = {meal: recipe_pool(conn, goal_type, meal, daily_calories)
             for meal in PLAN_MEAL_TYPES}
    used = set()
    previous_day = set()
    selections = []
    for day_index in range(7):
        best = None
        best_gap = None
        for _ in range(120):
            day_choices = []
            day_ids = set()
            total = 0.0
            complete = True
            for meal_type in PLAN_MEAL_TYPES:
                pool = pools[meal_type]
                candidates = [r for r in pool
                              if r["id"] not in used
                              and r["id"] not in previous_day
                              and r["id"] not in day_ids]
                if not candidates:
                    candidates = [r for r in pool
                                  if r["id"] not in used
                                  and r["id"] not in day_ids]
                if not candidates:
                    candidates = [r for r in pool if r["id"] not in used]
                if not candidates:
                    complete = False
                    break
                recipe = random.choice(candidates[:min(12, len(candidates))])
                day_choices.append((meal_type, recipe))
                day_ids.add(recipe["id"])
                total += recipe["calories"]
            if not complete:
                break
            gap = abs(total - daily_calories)
            if best is None or gap < best_gap:
                best = day_choices
                best_gap = gap
            if daily_calories * 0.85 <= total <= daily_calories * 1.15:
                break
        for meal_type, recipe in best:
            selections.append((day_index, meal_type, recipe["id"]))
            used.add(recipe["id"])
        previous_day = {recipe["id"] for _, recipe in best}
    return selections


def plan_detail(conn, plan_id: int, user_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, user_id)).fetchone()
    if row is None:
        return None
    plan = dict(row)
    days = [{"day_index": index, "meals": []} for index in range(7)]
    meals = conn.execute(
        "SELECT m.day_index, m.meal_type, m.recipe_id, r.name AS recipe_name, "
        "n.calories, n.protein_g, n.carbs_g, n.fat_g "
        "FROM plan_meals m JOIN recipes r ON r.id = m.recipe_id "
        "LEFT JOIN nutrition n ON n.recipe_id = m.recipe_id "
        "WHERE m.plan_id = ? ORDER BY m.day_index, m.id", (plan_id,)).fetchall()
    for meal in meals:
        item = dict(meal)
        item["nutrition_available"] = item["calories"] is not None
        item["nutrition_note"] = None if item["calories"] is not None else "暂无营养数据"
        days[item["day_index"]]["meals"].append(item)
    plan["days"] = days
    return plan


@router.get("/profile")
def read_profile(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        return {"profile": get_profile(conn, user["id"])}
    finally:
        conn.close()


@router.post("/profile")
def save_profile(body: ProfileBody, user: dict = Depends(get_current_user)):
    if body.sex not in ("男", "女"):
        raise HTTPException(status_code=400, detail="性别只能选择男或女")
    if not 100 <= body.height_cm <= 220:
        raise HTTPException(status_code=400, detail="身高需在 100-220cm 之间")
    if not 30 <= body.weight_kg <= 200:
        raise HTTPException(status_code=400, detail="体重需在 30-200kg 之间")
    age = date.today().year - body.birth_year
    if not 10 <= age <= 100:
        raise HTTPException(status_code=400, detail="年龄需在 10-100 岁之间")
    if body.activity_level not in ACTIVITY_FACTORS:
        raise HTTPException(status_code=400, detail="活动量只能选择久坐、轻度、中度或高度")
    if body.goal not in GOALS:
        raise HTTPException(status_code=400, detail="目标只能选择减脂、增肌或保持")
    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    values = (
        user["id"], body.sex, body.birth_year, body.height_cm, body.weight_kg,
        body.activity_level, body.body_fat_pct, body.waist_cm, body.goal,
        body.target_weight_kg, body.target_date, updated_at,
    )
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO body_profiles (user_id, sex, birth_year, height_cm, weight_kg, "
            "activity_level, body_fat_pct, waist_cm, goal, target_weight_kg, target_date, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET sex = excluded.sex, "
            "birth_year = excluded.birth_year, height_cm = excluded.height_cm, "
            "weight_kg = excluded.weight_kg, activity_level = excluded.activity_level, "
            "body_fat_pct = excluded.body_fat_pct, waist_cm = excluded.waist_cm, "
            "goal = excluded.goal, target_weight_kg = excluded.target_weight_kg, "
            "target_date = excluded.target_date, updated_at = excluded.updated_at",
            values,
        )
        conn.execute(
            "INSERT INTO body_records "
            "(user_id, date, weight_kg, body_fat_pct, waist_cm, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, NULL, ?) "
            "ON CONFLICT(user_id, date) DO NOTHING",
            (user["id"], date.today().isoformat(), body.weight_kg,
             body.body_fat_pct, body.waist_cm, now_str()),
        )
        conn.commit()
        return {"profile": get_profile(conn, user["id"])}
    finally:
        conn.close()


@router.get("/calc")
def health_calc(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        profile = require_profile(conn, user["id"])
    finally:
        conn.close()
    return calculate_health(profile)


@router.post("/plans")
def create_plan(body: PlanBody, user: dict = Depends(get_current_user)):
    if body.goal_type not in GOALS:
        raise HTTPException(status_code=400, detail="目标只能选择减脂、增肌或保持")
    if not 1 <= body.weeks <= 52:
        raise HTTPException(status_code=400, detail="周数需在 1-52 周之间")
    if body.target_weight_kg is not None and not 30 <= body.target_weight_kg <= 200:
        raise HTTPException(status_code=400, detail="目标体重需在 30-200kg 之间")
    conn = get_conn()
    try:
        profile = require_profile(conn, user["id"])
        calc_profile = dict(profile, goal=body.goal_type)
        calc = calculate_health(calc_profile)
        start = date.today()
        end = start + timedelta(weeks=body.weeks, days=-1)
        cur = conn.execute(
            "INSERT INTO plans (user_id, goal_type, start_date, end_date, target_weight_kg, "
            "daily_calories, protein_g, carbs_g, fat_g, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '进行中', ?)",
            (user["id"], body.goal_type, start.isoformat(), end.isoformat(),
             body.target_weight_kg, calc["target_calories"], calc["protein_g"],
             calc["carbs_g"], calc["fat_g"], datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        plan_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO plan_meals (plan_id, day_index, meal_type, recipe_id) VALUES (?, ?, ?, ?)",
            [(plan_id, *meal) for meal in generate_meal_rows(
                conn, body.goal_type, calc["target_calories"])],
        )
        conn.commit()
        return {"plan": plan_detail(conn, plan_id, user["id"])}
    finally:
        conn.close()


@router.get("/plans")
def list_plans(user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM plans WHERE user_id = ? ORDER BY created_at DESC, id DESC",
            (user["id"],)).fetchall()
        return {"plans": [dict(row) for row in rows]}
    finally:
        conn.close()


@router.get("/plans/{plan_id}")
def read_plan(plan_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        plan = plan_detail(conn, plan_id, user["id"])
        if plan is None:
            raise HTTPException(status_code=404, detail="计划不存在")
        return {"plan": plan}
    finally:
        conn.close()


@router.post("/plans/{plan_id}/regenerate")
def regenerate_plan(plan_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT goal_type, daily_calories FROM plans WHERE id = ? AND user_id = ?",
            (plan_id, user["id"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="计划不存在")
        meals = generate_meal_rows(conn, row["goal_type"], row["daily_calories"])
        conn.execute("DELETE FROM plan_meals WHERE plan_id = ?", (plan_id,))
        conn.executemany(
            "INSERT INTO plan_meals (plan_id, day_index, meal_type, recipe_id) VALUES (?, ?, ?, ?)",
            [(plan_id, *meal) for meal in meals],
        )
        conn.commit()
        return {"plan": plan_detail(conn, plan_id, user["id"])}
    finally:
        conn.close()


# ---------------- 体重记录 ----------------

@router.post("/records")
def save_body_record(body: RecordBody, user: dict = Depends(get_current_user)):
    if not 30 <= body.weight_kg <= 200:
        raise HTTPException(status_code=400, detail="体重需在 30-200kg 之间")
    day = parse_day(body.date)
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO body_records "
            "(user_id, date, weight_kg, body_fat_pct, waist_cm, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id, date) DO UPDATE SET "
            "weight_kg = excluded.weight_kg, body_fat_pct = excluded.body_fat_pct, "
            "waist_cm = excluded.waist_cm, note = excluded.note, "
            "created_at = excluded.created_at",
            (user["id"], day, body.weight_kg, body.body_fat_pct, body.waist_cm,
             (body.note or "").strip() or None, now_str()),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM body_records WHERE user_id = ? AND date = ?",
            (user["id"], day)).fetchone()
        return {"record": body_record(row)}
    finally:
        conn.close()


@router.get("/records")
def list_body_records(days: int = Query(default=30, ge=1, le=365),
                      user: dict = Depends(get_current_user)):
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM body_records WHERE user_id = ? AND date >= ? "
            "ORDER BY date ASC, id ASC", (user["id"], start)).fetchall()
    finally:
        conn.close()
    changes = {}
    previous = None
    for row in rows:
        changes[row["id"]] = None if previous is None else round(row["weight_kg"] - previous, 2)
        previous = row["weight_kg"]
    records = []
    for row in reversed(rows):
        item = body_record(row)
        item["change_kg"] = changes[row["id"]]
        records.append(item)
    return {"days": days, "records": records}


# ---------------- 饮食记录 ----------------

@router.post("/food-logs")
def create_food_log(body: FoodLogBody, user: dict = Depends(get_current_user)):
    day = parse_day(body.date)
    if body.meal_type not in LOG_MEAL_TYPES:
        raise HTTPException(status_code=400, detail="餐次只能是早餐、午餐、晚餐或加餐")
    if not 0 < body.servings <= 100:
        raise HTTPException(status_code=400, detail="份数需大于 0 且不超过 100")
    recipe_id = (body.recipe_id or "").strip() or None
    calories = protein = carbs = fat = None
    conn = get_conn()
    try:
        if recipe_id:
            recipe = conn.execute(
                "SELECT id, name FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            if recipe is None:
                raise HTTPException(status_code=404, detail="菜谱不存在")
            food_name = recipe["name"]
            nutrition = conn.execute(
                "SELECT calories, protein_g, carbs_g, fat_g FROM nutrition "
                "WHERE recipe_id = ?", (recipe_id,)).fetchone()
            if nutrition is not None:
                def scaled(key):
                    value = nutrition[key]
                    return None if value is None else round(value * body.servings, 2)
                calories = scaled("calories")
                protein = scaled("protein_g")
                carbs = scaled("carbs_g")
                fat = scaled("fat_g")
        else:
            food_name = (body.food_name or "").strip()
            if not food_name:
                raise HTTPException(status_code=400, detail="请填写食物名")
            if body.calories is None:
                raise HTTPException(status_code=400, detail="请填写热量")
            if body.calories < 0:
                raise HTTPException(status_code=400, detail="热量不能小于 0")
            calories = body.calories
            protein = body.protein_g
            carbs = body.carbs_g
            fat = body.fat_g
        created_at = now_str()
        cur = conn.execute(
            "INSERT INTO food_logs "
            "(user_id, date, meal_type, recipe_id, food_name, servings, calories, "
            "protein_g, carbs_g, fat_g, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user["id"], day, body.meal_type, recipe_id, food_name, body.servings,
             calories, protein, carbs, fat, created_at),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM food_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return {"log": food_log(row)}
    finally:
        conn.close()


@router.get("/food-logs")
def list_food_logs(date: str | None = Query(default=None),
                   user: dict = Depends(get_current_user)):
    day = parse_day(date)
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND date = ? ORDER BY id ASC",
            (user["id"], day)).fetchall()
    finally:
        conn.close()
    groups = []
    for meal_type in LOG_MEAL_TYPES:
        items = [food_log(row) for row in rows if row["meal_type"] == meal_type]
        groups.append({
            "meal_type": meal_type,
            "items": items,
            "totals": totals_from_rows(items),
        })
    return {"date": day, "meals": groups}


@router.delete("/food-logs/{log_id}")
def delete_food_log(log_id: int, user: dict = Depends(get_current_user)):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM food_logs WHERE id = ?", (log_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="饮食记录不存在")
        if row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="只能删除自己的饮食记录")
        conn.execute("DELETE FROM food_logs WHERE id = ?", (log_id,))
        conn.commit()
        return {"deleted": log_id}
    finally:
        conn.close()


@router.get("/daily-summary")
def daily_summary(date: str | None = Query(default=None),
                  user: dict = Depends(get_current_user)):
    day = parse_day(date)
    conn = get_conn()
    try:
        profile = require_profile(conn, user["id"])
        calc = calculate_health(profile)
        rows = conn.execute(
            "SELECT meal_type, calories, protein_g, carbs_g, fat_g FROM food_logs "
            "WHERE user_id = ? AND date = ? ORDER BY id", (user["id"], day)).fetchall()
    finally:
        conn.close()
    target = {
        "calories": calc["target_calories"],
        "protein_g": calc["protein_g"],
        "carbs_g": calc["carbs_g"],
        "fat_g": calc["fat_g"],
    }
    eaten = totals_from_rows(rows)
    remaining = {key: round(target[key] - eaten[key], 2) for key in target}
    meals = []
    for meal_type in LOG_MEAL_TYPES:
        meal_rows = [row for row in rows if row["meal_type"] == meal_type]
        meals.append({"meal_type": meal_type, "totals": totals_from_rows(meal_rows)})
    return {
        "date": day,
        "target": target,
        "eaten": eaten,
        "remaining": remaining,
        "meals": meals,
    }


# ---------------- 规则推荐 ----------------

def recommend_reason(item: dict, meal: str | None, remaining: float,
                     goal: str) -> str:
    calories = item["calories"]
    parts = [f"热量 {int(calories) if float(calories).is_integer() else calories} 大卡"]
    if item["protein_g"] is not None:
        protein = round(item["protein_g"], 1)
        parts.append(f"蛋白质 {int(protein) if protein.is_integer() else protein}g")
    if remaining > 0:
        parts.append(f"占今日剩余热量的 {round(calories / remaining * 100)}%")
    else:
        parts.append("今日剩余热量已用完，优先低热量")
    if meal:
        low, high = MEAL_RANGES[meal]
        if low <= calories <= high:
            parts.append(f"处于{meal}建议的 {low}–{high} 大卡区间")
        else:
            parts.append(f"最接近{meal}建议的 {low}–{high} 大卡区间")
    parts.append(f"适合{goal}目标")
    return "，".join(parts)


@router.get("/recommend")
def recommend_recipes(
    meal: str | None = Query(default=None),
    taste: str | None = Query(default=None),
    count: int = Query(default=5, ge=1, le=20),
    user: dict = Depends(get_current_user),
):
    if meal is not None and meal not in MEAL_RANGES:
        raise HTTPException(status_code=400, detail="meal 只能是早餐、午餐、晚餐或加餐")
    if taste is not None and taste not in VALID_TASTES:
        raise HTTPException(status_code=400,
                            detail=f"taste 只能是：{'、'.join(VALID_TASTES)}")
    day = date.today().isoformat()
    conn = get_conn()
    try:
        profile = require_profile(conn, user["id"])
        calc = calculate_health(profile)
        eaten = daily_totals(conn, user["id"], day)
        hidden = load_hidden(conn, user["id"])
        rows = conn.execute(
            "SELECT r.id, r.name, r.calories, r.taste_tags, r.ingredients, r.tools, "
            "n.calories AS n_calories, n.protein_g, n.carbs_g, n.fat_g "
            "FROM recipes r JOIN nutrition n ON n.recipe_id = r.id "
            "WHERE n.calories IS NOT NULL "
            "AND (r.category IS NULL OR r.category NOT IN ('甜品', '饮料')) "
            "AND r.name NOT IN ('蔗糖糖浆', '杨枝甘露', '速冻汤圆')"
        ).fetchall()
    finally:
        conn.close()
    candidates = []
    for row in rows:
        recipe = {
            "ingredients": json.loads(row["ingredients"] or "[]"),
            "tools": json.loads(row["tools"] or "[]"),
        }
        if hidden != ([], set()) and recipe_hidden(recipe, hidden[0], hidden[1]):
            continue
        tags = json.loads(row["taste_tags"] or "[]")
        if taste and taste not in tags:
            continue
        candidates.append({
            "id": row["id"],
            "name": row["name"],
            "calories": row["n_calories"],
            "protein_g": row["protein_g"],
            "carbs_g": row["carbs_g"],
            "fat_g": row["fat_g"],
        })
    goal = profile["goal"]
    meal_center = (sum(MEAL_RANGES[meal]) / 2) if meal else calc["target_calories"] / 3

    def goal_key(item):
        calories = item["calories"]
        protein = item["protein_g"] or 0
        if goal == "减脂":
            return (calories, -protein, item["id"])
        if goal == "增肌":
            return (item["protein_g"] is not None, protein, calories, item["id"])
        return (abs(calories - meal_center), -protein, item["id"])

    if meal:
        low, high = MEAL_RANGES[meal]
        inside = [item for item in candidates if low <= item["calories"] <= high]
        outside = [item for item in candidates if not low <= item["calories"] <= high]

        def distance(item):
            if item["calories"] < low:
                return low - item["calories"]
            return item["calories"] - high

        ordered = sorted(inside, key=goal_key)
        ordered += sorted(outside, key=lambda item: (distance(item), goal_key(item)))
    else:
        ordered = sorted(candidates, key=goal_key)
    picked = ordered[:count]
    remaining = round(calc["target_calories"] - eaten["calories"], 2)
    items = []
    for item in picked:
        low, high = MEAL_RANGES.get(meal, (None, None))
        item["in_meal_range"] = bool(meal and low <= item["calories"] <= high)
        item["meal_range"] = [low, high] if meal else None
        item["reason"] = recommend_reason(item, meal, remaining, goal)
        items.append(item)
    return {
        "date": day,
        "target_calories": calc["target_calories"],
        "remaining_calories": remaining,
        "meal": meal,
        "taste": taste,
        "items": items,
    }


# ---------------- 菜名模糊搜索 ----------------

@recipe_search_router.get("/api/recipes/search")
def search_recipe_names(q: str = Query(..., description="菜名关键词"),
                        user: dict = Depends(get_current_user)):
    keyword = q.strip()
    if not keyword:
        raise HTTPException(status_code=400, detail="请输入菜名关键词")
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT r.id, r.name, n.calories, r.source "
            "FROM recipes r LEFT JOIN nutrition n ON n.recipe_id = r.id "
            "WHERE r.name LIKE ? ESCAPE '\\' "
            "ORDER BY CASE WHEN r.name = ? THEN 0 ELSE 1 END, r.name LIMIT 10",
            (f"%{escaped}%", keyword),
        ).fetchall()
    finally:
        conn.close()
    return {"query": keyword, "items": [dict(row) for row in rows]}
