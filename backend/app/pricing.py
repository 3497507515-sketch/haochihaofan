"""食材成本估算：基准价表 + 单位换算（只算能确定性换算的，其余进 unpriced）"""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PRICES_PATH = DATA_DIR / "prices.json"
TIPS_PATH = DATA_DIR / "pick_tips.json"

WEIGHT_UNITS = {"g": 1, "克": 1, "千克": 1000, "kg": 1000, "公斤": 1000, "斤": 500, "两": 50}
VOLUME_UNITS = {"ml": 1, "毫升": 1, "L": 1000, "升": 1000}

# 同一种食材的不同写法归一到价格表的键
NAME_ALIASES = {
    "番茄": "西红柿",
    "米": "大米",
    "油": "食用油",
    "糖": "白糖",
    "白砂糖": "白糖",
    "五花肉": "猪五花肉",
    "生姜": "姜",
    "小葱": "葱",
    "蒜": "大蒜",
    "酱油": "生抽",
    "食用盐": "盐",
    "食盐": "盐",
    "肋排": "排骨",
}
WEIGHT_PRICE_ALIASES = {
    "土豆": "土豆（按克）",
}
FREE_INGREDIENTS = {
    "水", "清水", "开水", "温水", "热水", "凉水", "冷水", "冰水",
    "饮用水", "纯净水", "白开水",
}


def load_price_table() -> dict:
    return json.loads(PRICES_PATH.read_text(encoding="utf-8"))


def load_pick_tips() -> dict:
    if not TIPS_PATH.exists():
        return {}
    return json.loads(TIPS_PATH.read_text(encoding="utf-8"))


def _price_entry(name: str, prices: dict):
    entry = prices.get(name)
    if entry is None:
        entry = prices.get(NAME_ALIASES.get(name, ""))
    return entry


def _convert(amount, unit, entry):
    p_unit, p_price = entry["unit"], entry["price"]
    if unit in WEIGHT_UNITS and p_unit in WEIGHT_UNITS:
        return amount * WEIGHT_UNITS[unit] / WEIGHT_UNITS[p_unit] * p_price
    if unit in VOLUME_UNITS and p_unit in VOLUME_UNITS:
        return amount * VOLUME_UNITS[unit] / VOLUME_UNITS[p_unit] * p_price
    if unit == p_unit:
        return amount * p_price
    return None


def ingredient_cost(name: str, amount, unit, prices: dict, meats: dict | None = None):
    """返回该食材费用；无法计价返回 None（没价/没用量/单位换算不了）"""
    if name in FREE_INGREDIENTS:
        return 0.0
    if amount is None:
        return None
    entry = _price_entry(name, prices)
    if entry is not None:
        cost = _convert(amount, unit, entry)
        if cost is not None:
            return cost
    if unit in WEIGHT_UNITS:
        weight_entry = prices.get(WEIGHT_PRICE_ALIASES.get(name, ""))
        if weight_entry is not None:
            cost = _convert(amount, unit, weight_entry)
            if cost is not None:
                return cost
    if meats:
        meat_price = meats.get(NAME_ALIASES.get(name, name))
        if meat_price is not None and unit in WEIGHT_UNITS:
            return amount * WEIGHT_UNITS[unit] * meat_price / 1000
    return None


def compute_cost(ingredients: list, servings: int = 1, table: dict | None = None) -> dict:
    table = table or load_price_table()
    prices = table["prices"]
    meats = table.get("cctv", {}).get("meats", {})
    per_serving = 0.0
    unpriced = []
    for ing in ingredients:
        cost = ingredient_cost(ing["name"], ing.get("amount_per_serving"),
                               ing.get("unit"), prices, meats)
        if cost is None:
            unpriced.append(ing["name"])
        else:
            per_serving += cost
    per_serving = round(per_serving, 2)
    return {
        "cost_per_serving": per_serving,
        "total_cost": round(per_serving * servings, 2),
        "unpriced": unpriced,
        "as_of": table["as_of"],
        "note": table["note"],
    }


def has_amounts(ingredients: list) -> bool:
    return any(i.get("amount_per_serving") is not None for i in ingredients)
