import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "haochihaofan.db"
RECIPES_JSON = BASE_DIR / "data" / "recipes.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    cuisine TEXT,
    difficulty INTEGER,
    time_minutes INTEGER,
    calories INTEGER,
    protein_g REAL,
    carbs_g REAL,
    fat_g REAL,
    ingredients TEXT NOT NULL DEFAULT '[]',
    steps TEXT NOT NULL DEFAULT '[]',
    tips TEXT NOT NULL DEFAULT '[]',
    source_path TEXT,
    taste_tags TEXT NOT NULL DEFAULT '[]',
    source TEXT,
    video_url TEXT,
    source_url TEXT,
    tools TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    backup_email TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS families (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invite_code TEXT NOT NULL UNIQUE,
    creator_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS family_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES families(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL DEFAULT 'member',
    joined_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (family_id, user_id)
);

CREATE TABLE IF NOT EXISTS want_to_eat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES families(id),
    recipe_id TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    deadline TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (family_id, user_id, recipe_id)
);

CREATE TABLE IF NOT EXISTS votes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES want_to_eat(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (item_id, user_id)
);

CREATE TABLE IF NOT EXISTS menu (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    family_id INTEGER NOT NULL REFERENCES families(id),
    item_id INTEGER NOT NULL REFERENCES want_to_eat(id),
    recipe_id TEXT NOT NULL,
    date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (family_id, date, recipe_id)
);

CREATE TABLE IF NOT EXISTS hidden_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    UNIQUE (user_id, kind, name)
);

CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    recipe_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (user_id, recipe_id)
);

CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    recipe_id TEXT NOT NULL,
    viewed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (user_id, recipe_id)
);

CREATE TABLE IF NOT EXISTS body_profiles (
    user_id INTEGER UNIQUE REFERENCES users(id),
    sex TEXT,
    birth_year INTEGER,
    height_cm REAL,
    weight_kg REAL,
    activity_level TEXT,
    body_fat_pct REAL,
    waist_cm REAL,
    goal TEXT,
    target_weight_kg REAL,
    target_date TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS nutrition (
    recipe_id TEXT PRIMARY KEY REFERENCES recipes(id),
    calories REAL,
    protein_g REAL,
    carbs_g REAL,
    fat_g REAL,
    per_serving TEXT DEFAULT '1份',
    source TEXT
);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    goal_type TEXT,
    start_date TEXT,
    end_date TEXT,
    target_weight_kg REAL,
    daily_calories REAL,
    protein_g REAL,
    carbs_g REAL,
    fat_g REAL,
    status TEXT DEFAULT '进行中',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS plan_meals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER,
    day_index INTEGER,
    meal_type TEXT,
    recipe_id TEXT
);

CREATE TABLE IF NOT EXISTS body_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    date TEXT,
    weight_kg REAL,
    body_fat_pct REAL,
    waist_cm REAL,
    note TEXT,
    created_at TEXT,
    UNIQUE (user_id, date)
);

CREATE TABLE IF NOT EXISTS food_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    date TEXT,
    meal_type TEXT,
    recipe_id TEXT,
    food_name TEXT,
    servings REAL DEFAULT 1,
    calories REAL,
    protein_g REAL,
    carbs_g REAL,
    fat_g REAL,
    created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_food_logs_user_date
ON food_logs (user_id, date);
"""

JSON_FIELDS = ("ingredients", "steps", "tips", "taste_tags", "tools")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        # 旧库 families 没有 name 字段时补上，并用创建者名字回填
        cols = [r[1] for r in conn.execute("PRAGMA table_info(families)")]
        if "name" not in cols:
            conn.execute("ALTER TABLE families ADD COLUMN name TEXT")
        recipe_cols = [r[1] for r in conn.execute("PRAGMA table_info(recipes)")]
        for col in ("protein_g", "carbs_g", "fat_g"):
            if col not in recipe_cols:
                conn.execute(f"ALTER TABLE recipes ADD COLUMN {col} REAL")
        conn.execute(
            "UPDATE families SET name = ("
            "  SELECT username || '的家' FROM users WHERE users.id = families.creator_id"
            ") WHERE name IS NULL OR name = ''"
        )
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
        if count == 0:
            recipes = json.loads(RECIPES_JSON.read_text(encoding="utf-8"))
            rows = [
                (
                    r["id"], r["name"], r["category"], r["cuisine"],
                    r["difficulty"], r["time_minutes"], r["calories"],
                    r.get("protein_g"), r.get("carbs_g"), r.get("fat_g"),
                    json.dumps(r["ingredients"], ensure_ascii=False),
                    json.dumps(r["steps"], ensure_ascii=False),
                    json.dumps(r["tips"], ensure_ascii=False),
                    r["source_path"],
                    json.dumps(r["taste_tags"], ensure_ascii=False),
                )
                for r in recipes
            ]
            conn.executemany(
                "INSERT INTO recipes (id, name, category, cuisine, difficulty, "
                "time_minutes, calories, protein_g, carbs_g, fat_g, "
                "ingredients, steps, tips, source_path, "
                "taste_tags) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            conn.commit()
        conn.execute(
            "INSERT OR IGNORE INTO nutrition "
            "(recipe_id, calories, protein_g, carbs_g, fat_g, per_serving, source) "
            "SELECT id, calories, protein_g, carbs_g, fat_g, '1份', 'howtocook' "
            "FROM recipes WHERE calories IS NOT NULL"
        )
        conn.commit()
    finally:
        conn.close()


def row_to_recipe(row: sqlite3.Row) -> dict:
    recipe = dict(row)
    for field in JSON_FIELDS:
        recipe[field] = json.loads(recipe[field])
    return recipe


def get_all_recipes() -> list:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM recipes").fetchall()
        return [row_to_recipe(r) for r in rows]
    finally:
        conn.close()


def get_recipe_by_id(recipe_id: str):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        return row_to_recipe(row) if row else None
    finally:
        conn.close()


def get_nutrition_by_recipe_id(recipe_id: str):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT calories, protein_g, carbs_g, fat_g, per_serving, source "
            "FROM nutrition WHERE recipe_id = ?", (recipe_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
