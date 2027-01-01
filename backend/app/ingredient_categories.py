"""食材分类与厨具统计：从菜谱库聚合并按规则分类"""
import re
from collections import Counter

from .search import ALIASES

CATEGORY_ORDER = ["蛋奶豆制品", "蔬菜", "肉类水产", "主食", "调料", "水果", "其他"]

# 食材列表展示用归一：只影响 /api/ingredients 的聚合，不改搜索与价目表
DISPLAY_ALIASES = {
    "番茄": "西红柿",
    "米": "大米",
    "油": "食用油",
    "糖": "白糖",
    "白砂糖": "白糖",
    "五花肉": "猪五花肉",
    "生姜": "姜",
    "姜片": "姜",
    "姜末": "姜",
    "姜丝": "姜",
    "小葱": "葱",
    "葱花": "葱",
    "大葱": "葱",
    "葱段": "葱",
    "蒜": "大蒜",
    "蒜蓉": "大蒜",
    "蒜片": "大蒜",
    "蒜末": "大蒜",
    "酱油": "生抽",
    "食盐": "盐",
    "食用盐": "盐",
    "马铃薯": "土豆",
    "香菜叶": "香菜",
    "芹菜段": "芹菜",
    "莴笋叶": "莴笋",
    "干辣椒段": "干辣椒",
    "面包片": "面包",
    "黄瓜丝": "黄瓜",
    "猪肉末": "猪肉",
    "猪肉片": "猪肉",
    "牛肉末": "牛肉",
    "小葱花": "小葱",
    "盐量": "盐",
    "盐巴": "盐",
    "海盐": "盐",
    "精盐": "盐",
    "芝麻盐": "盐",
    "生姜末": "姜",
    "生姜片": "姜",
    "姜沫": "姜",
    "姜量": "姜",
    "老姜": "姜",
    "姜粉": "姜",
}
DISPLAY_CANONICALS = set(DISPLAY_ALIASES.values())

SUFFIX_PATTERN = re.compile(r"\s*(?:大约|约|足量|≥|适量)\s*$")
EMOJI_PATTERN = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]"
)

FRAGMENT_MARKERS = ("`", "?", "？", "用量为", "用量通常来说为", "体积", "可忽略")
FRAGMENT_PREFIXES = ("其中", "然后", "加入", "放入", "倒入")

WATER_NAMES = {"水", "清水", "开水", "凉水", "饮用水", "凉白开",
               "热水", "温水", "纯净水", "冷水", "冰水", "凉白开水",
               "沸水", "矿泉水", "水量", "葱姜水", "葱姜花椒水", "蒜水"}

EGG_DAIRY_EXACT = {"鸡蛋", "鸭蛋", "咸蛋", "皮蛋", "牛奶", "豆腐", "豆干", "腐竹",
                   "豆皮", "芝士", "黄油", "奶油"}
EGG_DAIRY_KEYWORDS = ("豆腐", "豆干", "腐竹", "豆皮", "芝士", "奶油")

VEGETABLE_KEYWORDS = (
    "菜", "瓜", "椒", "笋", "菇", "菌", "芽", "蒿", "芹", "菠", "茄", "藕", "芋",
    "薯", "萝卜", "葱", "姜", "蒜", "韭", "芦笋", "西兰花", "花菜", "白菜",
    "生菜", "油菜", "菠菜", "韭菜", "香菜", "木耳", "银耳", "海带", "紫菜",
)
VEGETABLE_EXACT = {"土豆", "马铃薯", "红薯", "紫薯", "西红柿", "番茄"}

MEAT_KEYWORDS = ("肉", "鸡", "鸭", "鹅", "猪", "牛", "羊", "兔", "鱼", "虾", "蟹",
                 "贝", "蛤", "螺", "鱿", "排骨", "里脊", "火腿", "香肠", "腊肉")

STAPLE_KEYWORDS = ("米", "面", "粉", "馒头", "包子", "饺子", "饼", "粥", "饭",
                   "粉丝", "米线", "年糕", "粽子", "汤圆", "面包")
STAPLE_EXACT = {"面条"}

SEASONING_KEYWORDS = ("油", "盐", "酱", "醋", "糖", "料酒", "蚝油", "豆瓣",
                      "花椒", "八角", "香叶", "桂皮", "辣椒")
SEASONING_EXACT = {"葱花", "蒜蓉"}

FRUIT_KEYWORDS = ("果", "蕉", "梨", "桃", "杏", "李", "枣", "葡萄", "橙", "桔",
                  "橘", "柚", "芒果", "菠萝", "草莓", "蓝莓", "樱桃", "苹果",
                  "柠檬", "猕猴桃", "火龙果", "榴莲", "西瓜", "哈密瓜")

# 规则里“桃”会误伤这些坚果种子，按需求示例固定归到其他
OTHER_OVERRIDES = {"花生", "核桃", "芝麻"}


def canonical_name(name: str) -> str:
    """先过列表展示归一，再沿现有别名规则收口（如 小葱花→小葱→葱）"""
    seen = set()
    current = name
    while current not in seen:
        seen.add(current)
        if current in DISPLAY_ALIASES:
            current = DISPLAY_ALIASES[current]
        elif current in DISPLAY_CANONICALS:
            break
        elif current in ALIASES:
            current = ALIASES[current]
        else:
            break
    return current


def is_fragment(name: str) -> bool:
    return (any(marker in name for marker in FRAGMENT_MARKERS)
            or name.startswith(FRAGMENT_PREFIXES))


def strip_amount_suffix(name: str) -> str:
    return SUFFIX_PATTERN.sub("", name.strip()).strip()


def is_display_junk(name: str) -> bool:
    return ("[" in name or "]" in name or "+" in name or "＋" in name
            or bool(EMOJI_PATTERN.search(name)))


def prepare_display_name(raw: str) -> str | None:
    name = strip_amount_suffix(raw)
    if not name or is_fragment(name) or is_display_junk(name) or name in WATER_NAMES:
        return None
    name = canonical_name(name)
    if not name or is_fragment(name) or is_display_junk(name) or name in WATER_NAMES:
        return None
    return name


def categorize(name: str) -> str:
    if name in OTHER_OVERRIDES:
        return "其他"
    if name in EGG_DAIRY_EXACT or any(k in name for k in EGG_DAIRY_KEYWORDS):
        return "蛋奶豆制品"
    # “葱花”“蒜蓉”是调料，不能因为含“葱/蒜”落到蔬菜
    if name in SEASONING_EXACT:
        return "调料"
    if any(k in name for k in VEGETABLE_KEYWORDS) or name in VEGETABLE_EXACT:
        return "蔬菜"
    if any(k in name for k in MEAT_KEYWORDS):
        return "肉类水产"
    if any(k in name for k in STAPLE_KEYWORDS) or name in STAPLE_EXACT:
        return "主食"
    if any(k in name for k in SEASONING_KEYWORDS) or name in SEASONING_EXACT:
        return "调料"
    if any(k in name for k in FRUIT_KEYWORDS):
        return "水果"
    return "其他"


def build_ingredient_categories(recipes: list) -> list:
    counts = Counter()
    for recipe in recipes:
        names = set()
        for ing in recipe.get("ingredients") or []:
            name = prepare_display_name(ing["name"])
            if name is not None:
                names.add(name)
        counts.update(names)
    by_category = {cat: [] for cat in CATEGORY_ORDER}
    for name, count in counts.items():
        by_category[categorize(name)].append({"name": name, "count": count})
    result = []
    for cat in CATEGORY_ORDER:
        items = sorted(by_category[cat], key=lambda x: (-x["count"], x["name"]))
        result.append({"category": cat, "items": items})
    return result


def build_tools(recipes: list) -> list:
    counts = Counter()
    for recipe in recipes:
        counts.update(set(recipe.get("tools") or []))
    return [{"name": name, "count": count}
            for name, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]
