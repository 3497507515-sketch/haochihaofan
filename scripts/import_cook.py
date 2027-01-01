# -*- coding: utf-8 -*-
"""导入 YunYouJun/cook 视频菜谱：去重、字段映射、写 recipes.json + SQLite"""
import csv
import json
import re
import sqlite3
from datetime import date
from pathlib import Path

from parse_recipes import filter_cook_tools

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CSV_PATH = DATA / "cook_recipe.csv"
ALIASES_PATH = DATA / "cook_aliases.json"
RECIPES_JSON = DATA / "recipes.json"
DB_PATH = DATA / "haochihaofan.db"

DIFFICULTY_MAP = {"简单": 1, "普通": 3, "困难": 5}
WESTERN_TAGS = ("法式", "法餐", "西式")

MOJIBAKE_RE = re.compile("[\ufffd\ue000-\uf8ff]")


def clean_text(s: str) -> str:
    return MOJIBAKE_RE.sub("", s or "").strip()


def normalize_name(name: str) -> str:
    """去空格 + 别名归一化（番茄↔西红柿、马铃薯↔土豆）"""
    s = re.sub(r"\s+", "", name)
    s = s.replace("西红柿", "番茄").replace("马铃薯", "土豆")
    return s


def split_tags(tags: str) -> list:
    return [t.strip() for t in re.split(r"[、,，]", tags or "") if t.strip()]


def parse_ingredients(stuff: str) -> list:
    names = [n.strip() for n in re.split(r"[、，,]", stuff or "") if n.strip()]
    out = []
    for i, n in enumerate(names):
        out.append({
            "name": n,
            "amount_per_serving": None,
            "unit": None,
            "optional": False,
            "is_main": i == 0,
        })
    return out


def build_video_url(bv: str):
    bv = (bv or "").strip()
    if not bv:
        return None
    if bv.upper().startswith("BV"):
        return f"https://www.bilibili.com/video/{bv}"
    m = re.match(r"^av(\d+)$", bv, re.IGNORECASE)
    if m:
        return f"https://www.bilibili.com/video/av{m.group(1)}"
    digits = re.match(r"^(\d+)$", bv)
    if digits:
        return f"https://www.bilibili.com/video/av{digits.group(1)}"
    return None


def main():
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8")))
    total = len(rows)
    print(f"cook CSV 行数: {total}")

    # 乱码清洗（当前快照为 0，规则保留）
    mojibake_rows = 0
    for r in rows:
        joined = " ".join(v for v in r.values() if v)
        if MOJIBAKE_RE.search(joined):
            mojibake_rows += 1
        for k in list(r.keys()):
            if r[k]:
                r[k] = clean_text(r[k])
    print(f"乱码清洗行数: {mojibake_rows}")

    # cook 内部去重：同名（归一化）留带 bv 的一条
    groups = {}
    for r in rows:
        groups.setdefault(normalize_name(r["name"]), []).append(r)
    kept, removed_dup = [], []
    for norm, items in groups.items():
        if len(items) == 1:
            kept.append(items[0])
            continue
        with_bv = [x for x in items if (x["bv"] or "").strip()]
        kept.append(with_bv[0] if with_bv else items[0])
        for x in items:
            if x is not kept[-1]:
                removed_dup.append(x["name"])
    print(f"cook 内部去重: 去掉 {len(removed_dup)} 条（{removed_dup[:6]}...）")

    # 与现有 373 道去重
    existing = json.loads(RECIPES_JSON.read_text(encoding="utf-8"))
    existing_norm = {normalize_name(r["name"]) for r in existing}
    overlapped, new_rows = [], []
    for r in kept:
        if normalize_name(r["name"]) in existing_norm:
            overlapped.append(r["name"])
        else:
            new_rows.append(r)
    print(f"与 HowToCook 重合: {len(overlapped)} 道（{overlapped[:8]}...）")
    print(f"cook 独有新菜: {len(new_rows)} 道")

    # 现有 HowToCook 道补 source 字段（parse_recipes 新输出已自带，这里兼容旧 JSON）
    for r in existing:
        r.setdefault("source", "howtocook")
        r.setdefault("video_url", None)
        r.setdefault("source_url", None)
        r.setdefault("tools", [])

    # 新菜对象
    new_recipes = []
    for r in new_rows:
        tags = split_tags(r["tags"])
        tastes = []
        for t in ("辣", "酸", "甜"):
            if any(t in tag for tag in tags):
                tastes.append(t)
        cuisine = "西餐" if any(any(w in tag for tag in tags) for w in WESTERN_TAGS) else "中餐"
        new_recipes.append({
            "id": f"cook_{r['id']}",
            "name": r["name"],
            "category": "视频菜谱",
            "cuisine": cuisine,
            "difficulty": DIFFICULTY_MAP.get(r["difficulty"]),
            "time_minutes": None,
            "calories": None,
            "protein_g": None,
            "carbs_g": None,
            "fat_g": None,
            "ingredients": parse_ingredients(r["stuff"]),
            "steps": [],
            "tips": [],
            "source_path": f"data/cook_recipe.csv#{r['id']}",
            "taste_tags": tastes[:2],
            "tools": filter_cook_tools(r.get("tools") or ""),
            "source": "cook",
            "video_url": build_video_url(r["bv"]),
            "source_url": (r["link"] or "").strip() or None,
        })

    all_recipes = existing + new_recipes
    RECIPES_JSON.write_text(json.dumps(all_recipes, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    print(f"recipes.json 写入: 共 {len(all_recipes)} 道")

    # SQLite：补列后整表重建（recipes 表与家庭数据互不影响）
    conn = sqlite3.connect(DB_PATH)
    try:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(recipes)")]
        for col in ("source", "video_url", "source_url", "tools"):
            if col not in cols:
                conn.execute(f"ALTER TABLE recipes ADD COLUMN {col} TEXT")
        for col in ("protein_g", "carbs_g", "fat_g"):
            if col not in cols:
                conn.execute(f"ALTER TABLE recipes ADD COLUMN {col} REAL")
        conn.execute("DELETE FROM recipes")
        insert_cols = ("id, name, category, cuisine, difficulty, time_minutes, calories, "
                       "protein_g, carbs_g, fat_g, "
                       "ingredients, steps, tips, source_path, taste_tags, "
                       "source, video_url, source_url, tools")
        conn.executemany(
            f"INSERT OR REPLACE INTO recipes ({insert_cols}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(
                r["id"], r["name"], r["category"], r["cuisine"], r["difficulty"],
                r["time_minutes"], r["calories"],
                r.get("protein_g"), r.get("carbs_g"), r.get("fat_g"),
                json.dumps(r["ingredients"], ensure_ascii=False),
                json.dumps(r["steps"], ensure_ascii=False),
                json.dumps(r["tips"], ensure_ascii=False),
                r["source_path"],
                json.dumps(r["taste_tags"], ensure_ascii=False),
                r.get("source"), r.get("video_url"), r.get("source_url"),
                json.dumps(r.get("tools") or [], ensure_ascii=False),
            ) for r in all_recipes],
        )
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
        by_source = dict(conn.execute(
            "SELECT source, COUNT(*) FROM recipes GROUP BY source").fetchall())
    finally:
        conn.close()
    print(f"SQLite recipes 总数: {count} | 按来源: {by_source}")

    # 快照元信息
    meta = {
        "download_date": date.today().isoformat(),
        "source": "https://github.com/YunYouJun/cook/tree/main/packages/data",
        "files": {
            "cook_recipe.csv": "recipe.csv",
            "cook_aliases.json": "aliases.json",
            "cook_food.json": "food.json",
        },
        "csv_rows": total,
        "internal_duplicates_removed": len(removed_dup),
        "overlap_with_howtocook": len(overlapped),
        "new_recipes_added": len(new_recipes),
        "mojibake_rows_cleaned": mojibake_rows,
    }
    (DATA / "cook_snapshot_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("快照元信息:", json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
