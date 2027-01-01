# -*- coding: utf-8 -*-
"""按 data/recipes.json 回填 nutrition 表的热量与三大营养素"""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECIPES_JSON = ROOT / "data" / "recipes.json"
DB_PATH = ROOT / "data" / "haochihaofan.db"


def main():
    recipes = json.loads(RECIPES_JSON.read_text(encoding="utf-8"))
    known = [r for r in recipes if r.get("calories") is not None]

    conn = sqlite3.connect(DB_PATH)
    try:
        updated = 0
        missing = []
        for r in known:
            cur = conn.execute(
                "UPDATE nutrition SET calories = ?, protein_g = ?, carbs_g = ?, fat_g = ? "
                "WHERE recipe_id = ?",
                (r["calories"], r.get("protein_g"), r.get("carbs_g"),
                 r.get("fat_g"), r["id"]),
            )
            if cur.rowcount:
                updated += 1
            else:
                missing.append(r["id"])
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM nutrition").fetchone()[0]
        with_macro = conn.execute(
            "SELECT COUNT(*) FROM nutrition WHERE protein_g IS NOT NULL "
            "OR carbs_g IS NOT NULL OR fat_g IS NOT NULL"
        ).fetchone()[0]
    finally:
        conn.close()

    print(f"有热量菜谱: {len(known)}")
    print(f"nutrition 更新: {updated} 条 | nutrition 总行数: {total}")
    print(f"含营养素行数: {with_macro}")
    if missing:
        print(f"nutrition 缺失行 {len(missing)} 条: {missing[:10]}")


if __name__ == "__main__":
    main()