# -*- coding: utf-8 -*-
"""阶段 2 验收：体重、饮食、规则推荐、菜名搜索、计划营养约束。"""
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

BASE = "http://127.0.0.1:8000"
DB_PATH = Path(__file__).resolve().parents[1] / "data" / "haochihaofan.db"
q = urllib.parse.quote
passed = 0
failed = 0
created_user_ids = []


def req(method, path, token=None, body=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode("utf-8"))
        except ValueError:
            return error.code, {}


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("PASS", name, detail)
    else:
        failed += 1
        print("FAIL", name, detail)


def register_and_login(username):
    password = "stage2123"
    status, body = req("POST", "/api/auth/register", body={
        "username": username, "password": password,
    })
    if status != 200:
        raise RuntimeError(f"注册失败 {status} {body}")
    created_user_ids.append(body["user"]["id"])
    status, body = req("POST", "/api/auth/login", body={
        "username": username, "password": password,
    })
    if status != 200:
        raise RuntimeError(f"登录失败 {status} {body}")
    return body["token"]


def cleanup():
    if not created_user_ids:
        return
    conn = sqlite3.connect(DB_PATH)
    try:
        marks = ",".join("?" for _ in created_user_ids)
        plan_ids = [r[0] for r in conn.execute(
            f"SELECT id FROM plans WHERE user_id IN ({marks})", created_user_ids)]
        if plan_ids:
            pmarks = ",".join("?" for _ in plan_ids)
            conn.execute(f"DELETE FROM plan_meals WHERE plan_id IN ({pmarks})", plan_ids)
        for table in ("food_logs", "body_records", "plans", "body_profiles",
                      "hidden_items", "favorites", "history", "auth_tokens"):
            conn.execute(f"DELETE FROM {table} WHERE user_id IN ({marks})", created_user_ids)
        conn.execute(f"DELETE FROM users WHERE id IN ({marks})", created_user_ids)
        conn.commit()
    finally:
        conn.close()


stamp = time.strftime("%H%M%S")
token_a = register_and_login("阶段2A" + stamp)
token_b = register_and_login("阶段2B" + stamp)
target_date = date.today().isoformat()

valid_profile = {
    "sex": "男", "birth_year": 2001, "height_cm": 175, "weight_kg": 70,
    "activity_level": "中度", "body_fat_pct": None, "waist_cm": None,
    "goal": "减脂", "target_weight_kg": 62, "target_date": None,
}

try:
    print("== 回归 ==")
    status, body = req("GET", "/api/search?ingredient=" + q("番茄"))
    check("回归 番茄 20/46", status == 200 and body.get("total") == 46
          and len(body.get("can_make", [])) == 20,
          f"total={body.get('total')} can={len(body.get('can_make', []))}")
    status, body = req("GET", "/api/search?ingredient=" + q("番茄") + "&taste=" + q("辣"))
    check("回归 番茄+辣 8", status == 200 and body.get("total") == 8, str(body.get("total")))
    status, body = req("GET", "/api/random?taste=" + q("辣") + "&count=5")
    check("回归 随机辣 148", status == 200 and body.get("total_matched") == 148,
          str(body.get("total_matched")))
    status, egg_recipe = req("GET", "/api/recipes/" + q("vegetable_dish_西红柿炒鸡蛋"))
    check("回归 西红柿成本 2.77", status == 200
          and (egg_recipe.get("cost") or {}).get("cost_per_serving") == 2.77,
          str((egg_recipe.get("cost") or {}).get("cost_per_serving")))
    status, pork = req("GET", "/api/recipes/" + q("meat_dish_南派红烧肉"))
    check("回归 南派红烧肉成本 33.0", status == 200
          and (pork.get("cost") or {}).get("cost_per_serving") == 33.0,
          str((pork.get("cost") or {}).get("cost_per_serving")))

    print("\n== 未登录 401 ==")
    unauth = [
        ("POST", "/api/health/records", {"weight_kg": 70}),
        ("GET", "/api/health/records", None),
        ("POST", "/api/health/food-logs", {}),
        ("GET", "/api/health/food-logs", None),
        ("DELETE", "/api/health/food-logs/1", None),
        ("GET", "/api/health/daily-summary", None),
        ("GET", "/api/health/recommend", None),
        ("GET", "/api/recipes/search?q=" + q("红烧"), None),
    ]
    for method, path, payload in unauth:
        status, body = req(method, path, body=payload)
        check("未登录 401 " + method + " " + path.split("?")[0], status == 401, str(status))

    print("\n== 身体档案与体重 ==")
    status, body = req("POST", "/api/health/profile", token_a, valid_profile)
    check("保存测试档案", status == 200, str(body))
    status, calc = req("GET", "/api/health/calc", token_a)
    check("阶段 1 目标热量 2194", calc.get("target_calories") == 2194, str(calc))

    status, first = req("POST", "/api/health/records", token_a,
                        {"date": "2026-11-22", "weight_kg": 70.0})
    check("记 11-22 体重", status == 200 and (first.get("record") or {}).get("weight_kg") == 70.0,
          str(first))
    status, overwrite = req("POST", "/api/health/records", token_a,
                            {"date": "2026-11-22", "weight_kg": 70.3})
    check("同日覆盖成功", status == 200
          and (overwrite.get("record") or {}).get("weight_kg") == 70.3, str(overwrite))
    status, body = req("GET", "/api/health/records?days=30", token_a)
    check("同日只保留一条", status == 200 and len(body.get("records", [])) == 1,
          str(len(body.get("records", []))))
    req("POST", "/api/health/records", token_a, {"date": "2026-11-22", "weight_kg": 70.0})
    status, second = req("POST", "/api/health/records", token_a,
                         {"date": "2026-11-23", "weight_kg": 69.5})
    check("记 11-23 体重", status == 200, str(second))
    status, body = req("GET", "/api/health/records?days=30", token_a)
    records = body.get("records", [])
    check("历史两条且最新在前", status == 200 and len(records) == 2
          and records[0].get("date") == "2026-11-23", str(records))
    latest_change = records[0].get("change_kg") if records else None
    check("最新变化 -0.5kg", latest_change == -0.5, str(latest_change))
    check("最早一条无变化", len(records) > 1 and records[1].get("change_kg") is None,
          str(records[1].get("change_kg") if len(records) > 1 else None))
    status, body = req("POST", "/api/health/records", token_a,
                       {"date": "2026-11-24", "weight_kg": 25})
    check("体重 25kg 中文 400", status == 400 and "体重" in str(body.get("detail")), str(body))
    status, body = req("GET", "/api/health/records", token_b)
    check("B 看不到 A 体重", status == 200 and body.get("records") == [], str(body))

    print("\n== 饮食记录 ==")
    log_payload = {
        "date": target_date, "meal_type": "午餐",
        "recipe_id": "vegetable_dish_西红柿炒鸡蛋",
        "food_name": "西红柿炒鸡蛋", "servings": 1,
    }
    status, created = req("POST", "/api/health/food-logs", token_a, log_payload)
    log = created.get("log") or {}
    log_id = log.get("id")
    check("午餐记录成功", status == 200 and bool(log_id), str(created))
    check("记录热量 252", log.get("calories") == 252, str(log.get("calories")))
    check("缺失营养不编造", log.get("protein_g") is None and log.get("carbs_g") is None
          and log.get("fat_g") is None, str(log))

    status, summary = req("GET", "/api/health/daily-summary?date=" + target_date, token_a)
    check("汇总目标 2194", status == 200
          and (summary.get("target") or {}).get("calories") == 2194, str(summary))
    check("已吃 252", (summary.get("eaten") or {}).get("calories") == 252, str(summary.get("eaten")))
    check("剩余 1942", (summary.get("remaining") or {}).get("calories") == 1942,
          str(summary.get("remaining")))
    meals = {m.get("meal_type"): m for m in summary.get("meals", [])}
    check("午餐汇总 252", (meals.get("午餐") or {}).get("totals", {}).get("calories") == 252,
          str(meals.get("午餐")))
    check("四餐分组", all(t in meals for t in ("早餐", "午餐", "晚餐", "加餐")),
          str(list(meals)))

    status, body = req("GET", "/api/health/food-logs?date=" + target_date, token_a)
    groups = {g.get("meal_type"): g for g in body.get("meals", [])}
    check("饮食按餐次分组", status == 200 and len(groups.get("午餐", {}).get("items", [])) == 1,
          str(body))
    status, body = req("GET", "/api/health/food-logs?date=" + target_date, token_b)
    check("B 看不到 A 饮食", status == 200
          and all(not g.get("items") for g in body.get("meals", [])), str(body))
    status, body = req("DELETE", f"/api/health/food-logs/{log_id}", token_b)
    check("B 删 A 饮食 403", status == 403, str(status))
    status, body = req("DELETE", f"/api/health/food-logs/{log_id}", token_a)
    check("A 删除饮食", status == 200, str(body))
    status, summary = req("GET", "/api/health/daily-summary?date=" + target_date, token_a)
    check("删除后已吃 0", (summary.get("eaten") or {}).get("calories") == 0, str(summary))

    status, body = req("POST", "/api/health/food-logs", token_a, {
        "date": target_date, "meal_type": "加餐",
        "food_name": "自制酸奶", "servings": 1, "calories": 120,
    })
    check("手动记食物 120", status == 200
          and (body.get("log") or {}).get("calories") == 120, str(body))
    custom_id = (body.get("log") or {}).get("id")
    if custom_id:
        req("DELETE", f"/api/health/food-logs/{custom_id}", token_a)

    status, no_nutrition = req("POST", "/api/health/food-logs", token_a, {
        "date": target_date, "meal_type": "晚餐",
        "recipe_id": "cook_0", "food_name": "视频菜谱", "servings": 1,
    })
    no_nutrition_log = no_nutrition.get("log") or {}
    check("无营养记录不编造", status == 200 and no_nutrition_log.get("calories") is None
          and no_nutrition_log.get("protein_g") is None, str(no_nutrition))
    if no_nutrition_log.get("id"):
        req("DELETE", f"/api/health/food-logs/{no_nutrition_log['id']}", token_a)

    print("\n== 规则推荐 ==")
    status, body = req("GET", "/api/health/recommend?meal=" + q("午餐")
                       + "&taste=" + q("辣") + "&count=5", token_a)
    check("无档案推荐 400（B）", req(
        "GET", "/api/health/recommend?count=5", token_b)[0] == 400)
    req("POST", "/api/health/food-logs", token_a, log_payload)
    status, rec = req("GET", "/api/health/recommend?meal=" + q("午餐")
                      + "&taste=" + q("辣") + "&count=5", token_a)
    items = rec.get("items") or []
    check("推荐返回 5 道", status == 200 and len(items) == 5, str(status))
    check("推荐目标与剩余", rec.get("target_calories") == 2194
          and rec.get("remaining_calories") == 1942, str(rec))
    check("每道有真实热量和理由", all(isinstance(i.get("calories"), (int, float))
                                  and i.get("reason") for i in items),
          str([(i.get("name"), i.get("calories")) for i in items]))
    check("每道有四项营养字段", all(
        all(k in i for k in ("protein_g", "carbs_g", "fat_g")) for i in items),
        str(items[0] if items else None))
    check("无蛋白数据不写高蛋白", all(
        (i.get("protein_g") is not None) or ("高蛋白" not in i.get("reason", ""))
        for i in items), str([i.get("reason") for i in items]))
    true_calories = True
    for item in items:
        status, detail = req("GET", "/api/recipes/" + q(item["id"]), token_a)
        nutrition = detail.get("nutrition") or {}
        if nutrition.get("calories") != item.get("calories"):
            true_calories = False
    check("推荐热量与营养表一致", true_calories, "")

    req("POST", "/api/hidden-items", token_a, {"kind": "ingredient", "name": "鸡蛋"})
    status, rec_hidden = req("GET", "/api/health/recommend?meal=" + q("午餐")
                             + "&count=5", token_a)
    hidden_items = rec_hidden.get("items") or []
    hidden_ok = len(hidden_items) == 5
    for item in hidden_items:
        status, detail = req("GET", "/api/recipes/" + q(item["id"]), token_a)
        if any("鸡蛋" in ing.get("name", "") for ing in detail.get("ingredients", [])):
            hidden_ok = False
    check("隐藏鸡蛋后推荐不含鸡蛋", hidden_ok,
          str([i.get("name") for i in hidden_items]))
    req("DELETE", "/api/hidden-items", token_a, {"kind": "ingredient", "name": "鸡蛋"})

    print("\n== 菜名模糊搜索 ==")
    status, body = req("GET", "/api/recipes/search?q=" + q("红烧"), token_a)
    results = body.get("items") or []
    check("菜名搜索最多 10 条", status == 200 and 0 < len(results) <= 10, str(len(results)))
    check("菜名搜索字段完整", all(
        all(k in item for k in ("id", "name", "calories", "source")) for item in results),
        str(results[:1]))
    status, body = req("GET", "/api/recipes/search?q=" + q("西红柿炒鸡蛋"), token_a)
    check("能搜到西红柿炒鸡蛋", status == 200
          and any(item.get("name") == "西红柿炒鸡蛋" for item in body.get("items", [])),
          str(body))

    print("\n== 计划收紧 ==")
    status, body = req("POST", "/api/health/plans", token_a,
                       {"goal_type": "减脂", "target_weight_kg": 62, "weeks": 4})
    plan = body.get("plan") or {}
    plan_meals = [meal for day in plan.get("days", []) for meal in day.get("meals", [])]
    check("计划仍为 21 餐", status == 200 and len(plan_meals) == 21, str(len(plan_meals)))
    check("21 餐全部有真实热量", len(plan_meals) == 21
          and all(meal.get("nutrition_available") and meal.get("calories") is not None
                  for meal in plan_meals),
          str([(m.get("recipe_name"), m.get("calories")) for m in plan_meals if m.get("calories") is None]))
    if plan.get("id"):
        status, body = req("POST", f"/api/health/plans/{plan['id']}/regenerate", token_a, {})
        new_meals = [meal for day in (body.get("plan") or {}).get("days", [])
                     for meal in day.get("meals", [])]
        check("重新生成仍全部有热量", status == 200 and len(new_meals) == 21
              and all(meal.get("calories") is not None for meal in new_meals),
              str(len(new_meals)))
finally:
    cleanup()

print(f"\nRESULT {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)