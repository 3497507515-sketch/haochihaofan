# -*- coding: utf-8 -*-
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

BASE = "http://127.0.0.1:8000"
passed = 0
failed = 0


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
    password = "health123"
    status, body = req("POST", "/api/auth/register", body={
        "username": username, "password": password,
    })
    check("注册 " + username, status == 200, str(body))
    status, body = req("POST", "/api/auth/login", body={
        "username": username, "password": password,
    })
    check("登录 " + username, status == 200 and bool(body.get("token")), str(status))
    return body.get("token", "")


q = urllib.parse.quote
stamp = time.strftime("%H%M%S")
token_a = register_and_login("健康A" + stamp)
token_b = register_and_login("健康B" + stamp)

status, body = req("GET", "/api/search?ingredient=" + q("番茄"))
check("回归 番茄 20/46", body.get("total") == 46 and len(body.get("can_make", [])) == 20,
      f"total={body.get('total')} can={len(body.get('can_make', []))}")
status, body = req("GET", "/api/search?ingredient=" + q("番茄") + "&taste=" + q("辣"))
check("回归 番茄+辣 8", body.get("total") == 8, str(body.get("total")))
status, body = req("GET", "/api/search?ingredient=" + q("五花肉"))
check("回归 五花肉 23", body.get("total") == 23, str(body.get("total")))
status, egg = req("GET", "/api/recipes/" + q("vegetable_dish_西红柿炒鸡蛋"), token_a)
check("回归 西红柿炒鸡蛋 2.77", (egg.get("cost") or {}).get("cost_per_serving") == 2.77,
      str((egg.get("cost") or {}).get("cost_per_serving")))
status, pork = req("GET", "/api/recipes/" + q("meat_dish_南派红烧肉"), token_a)
check("回归 南派红烧肉 33.00", (pork.get("cost") or {}).get("cost_per_serving") == 33.0,
      str((pork.get("cost") or {}).get("cost_per_serving")))
status, body = req("GET", "/api/random?taste=" + q("辣") + "&count=5")
check("回归 随机辣 148", body.get("total_matched") == 148, str(body.get("total_matched")))

status, body = req("POST", "/api/favorites/" + q("vegetable_dish_西红柿炒鸡蛋"), token_a, {})
check("回归 收藏", status == 200 and body.get("favorited") is True, str(body))
status, body = req("GET", "/api/favorites", token_a)
check("回归 收藏列表", any(x.get("id") == "vegetable_dish_西红柿炒鸡蛋" for x in body.get("items", [])))
status, body = req("GET", "/api/history", token_a)
check("回归 历史", any(x.get("id") == "vegetable_dish_西红柿炒鸡蛋" for x in body.get("items", [])))

status, body = req("POST", "/api/families", token_a, {"name": "健康回归" + stamp})
family_id = (body.get("family") or {}).get("id")
check("回归 建家庭", status == 200 and bool(family_id), str(body))
status, body = req("POST", f"/api/families/{family_id}/want-to-eat", token_a,
                   {"recipe_id": "vegetable_dish_西红柿炒鸡蛋"})
item_id = (body.get("item") or {}).get("id")
check("回归 我想吃", status == 200 and bool(item_id), str(body))
status, body = req("POST", f"/api/families/{family_id}/want-to-eat/{item_id}/vote", token_a, {})
check("回归 投票", status == 200 and body.get("vote_count") == 1, str(body))
menu_date = (date.today() + timedelta(days=1)).isoformat()
status, body = req("POST", f"/api/families/{family_id}/menu", token_a,
                   {"item_id": item_id, "date": menu_date})
check("回归 排期", status == 200 and bool(body.get("menu")), str(body))
status, body = req("GET", f"/api/families/{family_id}/shopping-list?date={menu_date}", token_a)
check("回归 采购清单", status == 200 and len(body.get("items", [])) > 0,
      f"rows={len(body.get('items', []))}")

unauthenticated = [
    ("GET", "/api/health/profile", None),
    ("POST", "/api/health/profile", {}),
    ("GET", "/api/health/calc", None),
    ("POST", "/api/health/plans", {}),
    ("GET", "/api/health/plans", None),
    ("GET", "/api/health/plans/1", None),
    ("POST", "/api/health/plans/1/regenerate", {}),
]
for method, path, payload in unauthenticated:
    status, body = req(method, path, body=payload)
    check("未登录 401 " + method + " " + path, status == 401, str(status))

status, body = req("GET", "/api/health/profile", token_a)
check("新用户档案为 null", status == 200 and body.get("profile") is None, str(body))
status, body = req("GET", "/api/health/calc", token_a)
check("无档案计算 400", status == 400 and body.get("detail") == "请先填写身体档案", str(body))

valid_profile = {
    "sex": "男", "birth_year": 2001, "height_cm": 175, "weight_kg": 70,
    "activity_level": "中度", "body_fat_pct": None, "waist_cm": None,
    "goal": "减脂", "target_weight_kg": 62, "target_date": None,
}
for field, value, label in [
    ("height_cm", 99, "身高"), ("weight_kg", 29, "体重"), ("birth_year", date.today().year - 9, "年龄"),
]:
    invalid = dict(valid_profile)
    invalid[field] = value
    status, body = req("POST", "/api/health/profile", token_a, invalid)
    check("档案校验 " + label, status == 400 and label in str(body.get("detail")), str(body))

status, body = req("POST", "/api/health/profile", token_a, valid_profile)
check("保存身体档案", status == 200 and (body.get("profile") or {}).get("weight_kg") == 70, str(body))
status, body = req("GET", "/api/health/profile", token_b)
check("B 看不到 A 档案", status == 200 and body.get("profile") is None, str(body))
status, calc = req("GET", "/api/health/calc", token_a)
expected = {
    "bmi": 22.9, "bmi_category": "正常", "bmr": 1674, "tdee": 2594,
    "target_calories": 2194, "protein_g": 84, "fat_g": 61, "carbs_g": 327,
}
for key, value in expected.items():
    actual = calc.get(key)
    ok = abs(actual - value) <= 1 if isinstance(value, (int, float)) and isinstance(actual, (int, float)) else actual == value
    check("热量计算 " + key, status == 200 and ok, f"actual={actual} expected={value}")

female_profile = dict(valid_profile, sex="女", height_cm=160, weight_kg=40,
                      activity_level="久坐", target_weight_kg=None)
status, body = req("POST", "/api/health/profile", token_b, female_profile)
status, female_calc = req("GET", "/api/health/calc", token_b)
check("最低热量保护", female_calc.get("target_calories") == 1200
      and female_calc.get("adjustment_note") == "已按最低值调整", str(female_calc))

status, body = req("POST", "/api/health/plans", token_a,
                   {"goal_type": "减脂", "target_weight_kg": 62, "weeks": 4})
plan = body.get("plan") or {}
plan_id = plan.get("id")
check("生成计划", status == 200 and bool(plan_id), str(body))
check("计划目标数字不变", plan.get("daily_calories") == 2194 and plan.get("protein_g") == 84
      and plan.get("fat_g") == 61 and plan.get("carbs_g") == 327, str(plan))
days = plan.get("days") or []
meals = [meal for day in days for meal in day.get("meals", [])]
check("7 天 21 餐", len(days) == 7 and len(meals) == 21
      and all(day.get("meals") and len(day["meals"]) == 3 for day in days), f"days={len(days)} meals={len(meals)}")
check("每餐有菜名", len(meals) == 21 and all(meal.get("recipe_name") for meal in meals))
check("一周菜不重复", len({meal.get("recipe_id") for meal in meals}) == 21,
      str(len({meal.get("recipe_id") for meal in meals})))
original_ids = [meal.get("recipe_id") for meal in meals]

status, body = req("GET", "/api/health/plans", token_a)
check("计划列表最新在前", status == 200 and body.get("plans") and body["plans"][0].get("id") == plan_id,
      str(body))
status, body = req("GET", "/api/health/plans", token_b)
check("B 看不到 A 计划", status == 200 and all(p.get("id") != plan_id for p in body.get("plans", [])), str(body))
status, body = req("GET", f"/api/health/plans/{plan_id}", token_b)
check("B 不能读 A 计划详情", status == 404, str(status))
status, body = req("POST", f"/api/health/plans/{plan_id}/regenerate", token_b, {})
check("B 不能改 A 计划", status == 404, str(status))

status, body = req("POST", f"/api/health/plans/{plan_id}/regenerate", token_a, {})
regenerated = body.get("plan") or {}
new_meals = [meal for day in regenerated.get("days", []) for meal in day.get("meals", [])]
check("重新生成菜变化", status == 200 and len(new_meals) == 21
      and [meal.get("recipe_id") for meal in new_meals] != original_ids, str(status))
check("重新生成目标不变", regenerated.get("daily_calories") == 2194
      and regenerated.get("protein_g") == 84 and regenerated.get("fat_g") == 61
      and regenerated.get("carbs_g") == 327, str(regenerated))

check("西红柿炒鸡蛋营养 252", (egg.get("nutrition") or {}).get("calories") == 252
      and (egg.get("nutrition") or {}).get("protein_g") is None, str(egg.get("nutrition")))
status, no_nutrition = req("GET", "/api/recipes/cook_0")
check("无热量菜谱 nutrition=null", status == 200 and no_nutrition.get("nutrition") is None,
      str(no_nutrition.get("nutrition")))

print(f"\nRESULT {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
