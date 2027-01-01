# -*- coding: utf-8 -*-
"""第 4 步验收：我想吃 / 投票 / 截止 / 排期 / 采购清单
使用当前数据库账号：蔡羽2（建测试家庭）、xiaoli（成员）、outsider_test（非成员）。
脚本自建自清，不碰“我的家庭”(id=2) 的真实数据。
"""
import json
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = "http://127.0.0.1:8000"
DB = Path(__file__).resolve().parent.parent / "data" / "haochihaofan.db"
TEST_FAMILY_NAME = "自动化测试家庭"


def req(method, path, token=None, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def login(u, p):
    s, d = req("POST", "/api/auth/login", body={"username": u, "password": p})
    assert s == 200, (u, d)
    return d["token"]


def register_if_missing(u, p):
    req("POST", "/api/auth/register", body={"username": u, "password": p})


def cleanup_previous_runs():
    """删掉上次运行留下的测试家庭及其全部关联数据"""
    conn = sqlite3.connect(DB)
    try:
        rows = conn.execute("SELECT id FROM families WHERE name = ?",
                            (TEST_FAMILY_NAME,)).fetchall()
        for (fid,) in rows:
            item_ids = [r[0] for r in conn.execute(
                "SELECT id FROM want_to_eat WHERE family_id = ?", (fid,))]
            for iid in item_ids:
                conn.execute("DELETE FROM votes WHERE item_id = ?", (iid,))
            conn.execute("DELETE FROM want_to_eat WHERE family_id = ?", (fid,))
            conn.execute("DELETE FROM menu WHERE family_id = ?", (fid,))
            conn.execute("DELETE FROM family_members WHERE family_id = ?", (fid,))
            conn.execute("DELETE FROM families WHERE id = ?", (fid,))
        conn.commit()
    finally:
        conn.close()


cleanup_previous_runs()
register_if_missing("outsider_test", "outsider123")

A = login("蔡羽2", "caiyu2123")   # 发起/创建者
B = login("xiaoli", "li123456")   # 成员
C = login("outsider_test", "outsider123")  # 非成员

print("== 0. 创建测试家庭 ==")
s, d = req("POST", "/api/families", A, {"name": TEST_FAMILY_NAME})
assert s == 200, d
fam = d["family"]["id"]
code = d["family"]["invite_code"]
print(f"  家庭 id={fam}，邀请码={code}")
print("  B 加入:", req("POST", "/api/families/join", B, {"invite_code": code}))

print("\n== 1. A 发我想吃：西红柿炒鸡蛋 ==")
s, d = req("POST", f"/api/families/{fam}/want-to-eat", A,
           {"recipe_id": "vegetable_dish_西红柿炒鸡蛋"})
print(" ", s, d["item"])
item_a = d["item"]["id"]

print("\n== 2. B 看列表（票数应为 0） ==")
s, d = req("GET", f"/api/families/{fam}/want-to-eat", B)
for i in d["items"]:
    print(f"  #{i['id']} {i['recipe_name']} | 发起: {i['username']} | 票数: {i['vote_count']} | can_vote: {i['can_vote']}")

print("\n== 3. 投票序列 ==")
print("  B 投 1 票:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", B))
print("  B 再投（应 400）:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", B))
print("  A 投 1 票:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", A))
print("  B 取消（应回 1）:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote/cancel", B))
print("  B 再投（应回 2）:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", B))

print("\n== 4. C（非成员）投票（应 403） ==")
print(" ", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", C))

print("\n== 5. 改截止 1 分钟后，等 65 秒 ==")
deadline = (datetime.now() + timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
print("  改截止:", req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/deadline",
                      A, {"deadline": deadline}))
time.sleep(65)
print("  过期后 B 投票（应 403）:",
      req("POST", f"/api/families/{fam}/want-to-eat/{item_a}/vote", B))
s, d = req("GET", f"/api/families/{fam}/want-to-eat", B)
for i in d["items"]:
    if i["id"] == item_a:
        print(f"  列表 can_vote: {i['can_vote']}")

print("\n== 6. 排期 ==")
s, d = req("POST", f"/api/families/{fam}/want-to-eat", B, {"recipe_id": "staple_蛋包饭"})
item_egg = d["item"]["id"]
s, d = req("POST", f"/api/families/{fam}/want-to-eat", B,
           {"recipe_id": "vegetable_dish_西红柿炒鸡蛋"})
item_dup = d["item"]["id"]
print("  排西红柿炒鸡蛋到 2026-11-25:",
      req("POST", f"/api/families/{fam}/menu", A,
          {"item_id": item_a, "date": "2026-11-25"}))
print("  同日排同一道（应 400）:",
      req("POST", f"/api/families/{fam}/menu", A,
          {"item_id": item_dup, "date": "2026-11-25"}))
s, d = req("POST", f"/api/families/{fam}/menu", A,
           {"item_id": item_egg, "date": "2026-11-25"})
print("  同日排蛋包饭:", s, d.get("menu", d))
s, d = req("GET", f"/api/families/{fam}/menu?week=2026-11-23", B)
for day in d["days"]:
    if day["dishes"]:
        print("  ", day["date"], day["weekday"], [x["recipe_name"] for x in day["dishes"]])
menu_ids = [x["menu_id"] for day in d["days"] for x in day["dishes"]]

print("\n== 7. 采购清单 2026-11-25 ==")
s, d = req("GET", f"/api/families/{fam}/shopping-list?date=2026-11-25", B)
print("  菜品:", d["dishes"])
for it in d["items"]:
    if it["name"] == "鸡蛋":
        print("  鸡蛋行:", it)

print("\n== 8. 取消排期 ==")
for mid in menu_ids:
    print("  取消", mid, req("DELETE", f"/api/families/{fam}/menu/{mid}", A)[0])
s, d = req("GET", f"/api/families/{fam}/menu?week=2026-11-23", B)
for day in d["days"]:
    if day["date"] == "2026-11-25":
        print("  11-25 排期:", day["dishes"] or "空")

print("\n== 9. 清理测试家庭 ==")
cleanup_previous_runs()
print("  完成")
