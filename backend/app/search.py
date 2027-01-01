"""搜菜匹配逻辑：主食材命中 -> 候选；按缺的辅料数分“能做/差一点就能做”"""
import json
from pathlib import Path

# 常见叫法别名（双向）
ALIASES = {
    "番茄": "西红柿",
    "马铃薯": "土豆",
    "地瓜": "红薯",
    "青笋": "莴笋",
    "圆白菜": "包菜",
    "卷心菜": "包菜",
}

COOK_ALIASES_ADDED = 0


def _merge_cook_aliases() -> int:
    """把 YunYouJun/cook 的别名并入（不覆盖现有规则），返回新增条数"""
    path = Path(__file__).resolve().parents[2] / "data" / "cook_aliases.json"
    if not path.exists():
        return 0
    try:
        cook = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return 0
    added = 0
    for alias, canonical in cook.items():
        alias, canonical = str(alias).strip(), str(canonical).strip()
        if not alias or not canonical or alias == canonical:
            continue
        if ALIASES.get(alias) == canonical or ALIASES.get(canonical) == alias:
            continue
        ALIASES[alias] = canonical
        added += 1
    return added


COOK_ALIASES_ADDED = _merge_cook_aliases()

# 家常调料：默认家里有，不计入“缺的辅料”
STAPLES = {
    "油", "食用油", "植物油", "花生油", "菜籽油", "盐", "食盐", "糖", "白糖",
    "白砂糖", "冰糖", "生抽", "老抽", "酱油", "醋", "白醋", "陈醋", "香醋",
    "料酒", "黄酒", "蚝油", "香油", "芝麻油", "味精", "鸡精", "味素",
    "胡椒粉", "黑胡椒粉", "白胡椒粉", "花椒", "花椒粉", "八角", "桂皮", "香叶",
    "淀粉", "生粉", "面粉", "水", "开水", "温水", "清水", "纯净水", "葱", "姜", "蒜", "大葱",
    "小葱", "葱花", "葱段", "姜片", "蒜瓣", "蒜蓉", "姜蒜", "葱姜蒜", "调味品",
    "豆瓣酱", "辣椒", "干辣椒",
}

TOOL_KEYWORDS = (
    "锅", "刀", "碗", "盘", "筷", "勺", "铲", "案板", "砧板", "油刷",
    "烤箱", "微波炉", "电饭煲", "空气炸锅", "榨汁机", "料理机", "滤网",
    "称", "量杯", "冰箱", "燃气灶", "高压锅",
)


def expand_terms(term: str) -> set:
    """返回 term 及其别名集合"""
    term = term.strip()
    terms = {term}
    for a, b in ALIASES.items():
        if term == a:
            terms.add(b)
        elif term == b:
            terms.add(a)
    return {t for t in terms if t}


def term_matches(term: str, ingredient_name: str) -> bool:
    """别名展开后做包含匹配（双向，长度>=2 才允许子串）"""
    name = ingredient_name.strip()
    for t in expand_terms(term):
        if t == name:
            return True
        if len(t) >= 2 and t in name:
            return True
        if len(name) >= 2 and name in t:
            return True
    return False


def is_staple(name: str) -> bool:
    return name.strip() in STAPLES


def is_tool(name: str) -> bool:
    return any(k in name for k in TOOL_KEYWORDS)


def match_recipe(recipe: dict, have_terms: list, exclude_terms: list) -> dict | None:
    """返回匹配结果，不匹配返回 None"""
    ingredients = recipe["ingredients"]

    # 排除食材：命中任何一个食材就整道过滤
    for exc in exclude_terms:
        for ing in ingredients:
            if term_matches(exc, ing["name"]):
                return None

    # 主食材命中判断
    mains = [ing for ing in ingredients if ing.get("is_main")]
    main_hit = any(
        term_matches(have, m["name"]) for have in have_terms for m in mains
    )
    if not main_hit:
        return None

    # 缺的辅料：非主食材、非常备调料、非工具、不在已有清单里
    missing = []
    for ing in ingredients:
        if ing.get("is_main"):
            continue
        name = ing["name"]
        if is_staple(name) or is_tool(name):
            continue
        if any(term_matches(have, name) for have in have_terms):
            continue
        missing.append(name)

    if len(missing) == 0:
        match_type = "can_make"
    elif len(missing) <= 2:
        match_type = "almost"
    else:
        return None

    return {"match_type": match_type, "missing_ingredients": missing}


def recipe_hidden(recipe: dict, hidden_ingredients: list, hidden_tools: set) -> bool:
    """隐藏过滤：命中隐藏厨具或隐藏食材（含别名）就整道跳过"""
    if hidden_tools and set(recipe.get("tools") or []) & hidden_tools:
        return True
    if hidden_ingredients:
        for item in recipe.get("ingredients") or []:
            for h in hidden_ingredients:
                if term_matches(h, item["name"]):
                    return True
    return False


def search_recipes(recipes: list, have_terms: list, exclude_terms: list,
                   taste: str | None, difficulty: int | None,
                   max_time: int | None, hidden=None,
                   required_tools=None) -> list:
    results = []
    for recipe in recipes:
        if difficulty is not None and recipe["difficulty"] != difficulty:
            continue
        if max_time is not None and recipe["time_minutes"] is not None \
                and recipe["time_minutes"] > max_time:
            continue
        # 口味：选了就必须带该标签（空标签不通过）
        if taste and taste not in recipe["taste_tags"]:
            continue
        if hidden is not None:
            hidden_ing, hidden_tools = hidden
            if recipe_hidden(recipe, hidden_ing, hidden_tools):
                continue
        if required_tools:
            tools = set(recipe.get("tools") or [])
            if tools and not (tools & set(required_tools)):
                continue

        matched = match_recipe(recipe, have_terms, exclude_terms)
        if not matched:
            continue
        summary = {k: recipe[k] for k in
                   ("id", "name", "category", "cuisine", "difficulty",
                    "time_minutes", "calories", "taste_tags", "source")}
        summary.update(matched)
        results.append(summary)

    order = {"can_make": 0, "almost": 1}
    results.sort(key=lambda r: (order[r["match_type"]],
                                len(r["missing_ingredients"])))
    return results
