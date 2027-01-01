# -*- coding: utf-8 -*-
"""解析 HowToCook 仓库 dishes/ 目录下的全部菜谱，输出 data/recipes.json"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISHES_DIR = ROOT / "HowToCook" / "dishes"
OUTPUT = ROOT / "data" / "recipes.json"

CATEGORY_MAP = {
    "vegetable_dish": "素菜",
    "meat_dish": "荤菜",
    "aquatic": "水产",
    "breakfast": "早餐",
    "staple": "主食",
    "soup": "汤粥",
    "dessert": "甜品",
    "drink": "饮料",
    "condiment": "调料",
    "semi-finished": "半成品",
}

WESTERN_KEYWORDS = [
    "意式", "意面", "牛排", "披萨", "汉堡", "三明治", "西式", "法式",
    "美式", "罗宋", "沙拉", "焗", "通心粉", "千层面", "马苏里拉", "吐司",
]

TOOL_KEYWORDS = [
    "锅", "刀", "碗", "盘", "筷", "勺", "铲", "案板", "砧板", "油刷",
    "烤箱", "微波炉", "电饭煲", "空气炸锅", "榨汁机", "料理机", "滤网",
    "称", "量杯", "冰箱", "燃气灶", "鏊子", "蒸炉", "筛网", "筛子",
]

# 含这些字的真实食材名，不按工具处理（如 火锅底料、二锅头、麻辣香锅调料）
TOOL_EXCEPTIONS = ("火锅", "锅头", "香锅")

SECTION_NAMES = ["必备原料和工具", "计算", "操作", "附加内容"]


def split_sections(text: str) -> dict:
    """按 ## 标题切分正文，返回 {标题: 内容}"""
    sections = {}
    current = None
    buf = []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                sections[current] = "\n".join(buf)
            current = m.group(1)
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf)
    return sections


def parse_bullet_items(section_text: str) -> list:
    """提取列表条目文字（- 或 * 开头）"""
    items = []
    for line in section_text.splitlines():
        m = re.match(r"^\s*[-*+]\s+(.+?)\s*$", line)
        if m:
            items.append(m.group(1))
    return items


UNITS = "毫升|克|毫克|升|千克|斤|两|个|只|片|块|根|条|颗|粒|瓣|勺|汤匙|茶匙|杯|碗|把|撮|滴|节|段|cm|毫米|ml|g|kg|L|包|袋|盒|罐|枚|头|朵|串"

CN_NUMERALS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
               "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5}


def parse_amount(text: str):
    """从文本中提取 (数值, 单位)。支持整数/小数/分数/简单中文数字。"""
    m = re.search(rf"(\d+(?:\.\d+)?(?:\s*/\s*\d+)?)\s*({UNITS})", text)
    if m:
        num_str = m.group(1).replace(" ", "")
        if "/" in num_str:
            a, b = num_str.split("/")
            value = float(a) / float(b) if float(b) else None
        else:
            value = float(num_str)
    else:
        m = re.search(rf"([一二两三四五六七八九十半])({UNITS})", text)
        if not m:
            return None, None
        value = CN_NUMERALS[m.group(1)]
    if value is not None and value == int(value):
        value = int(value)
    return value, m.group(2)


def clean_ingredient_name(raw: str) -> tuple:
    """去掉备注括号，返回 (名字, 是否可选)"""
    optional = "可选" in raw
    name = re.sub(r"[（(][^）)]*[）)]", "", raw).strip()
    name = name.rstrip("，,。;；+ ")
    return name, optional


# 行首的新鲜度/描述词：剥掉后剩下真食材名才留，剥完为空才丢
FRESH_PREFIX_RE = re.compile(r"^(未过期|新鲜|一般|优质|正宗|新买|现成|当季)的?")

# 整条就是描述词的，不能当食材
DESC_ONLY = {"一般", "新鲜", "未过期", "适量", "少许", "若干", "现成", "优质", "正宗"}

# 原文小标题词 + 家里自来水说法：不是要买的食材，直接丢
JUNK_INGREDIENT_NAMES = {
    "工具", "主料", "辅料", "必备", "做法", "步骤", "计算",
    "凉水", "开水", "温水", "热水",
}


def strip_descriptive_noise(s: str) -> str:
    """剥行首描述词 -> 取“的”后的真名 -> 去行首“数字+量词”（一袋/两片等）"""
    prev = None
    while prev != s:
        prev = s
        s = FRESH_PREFIX_RE.sub("", s).strip()
    if "的" in s:
        tail = s.split("的")[-1].strip()
        # 只有尾巴是干净的短名字才用；“用量为…”“大小计算。”这类不切
        if "用量" not in tail and re.fullmatch(r"[一-龥A-Za-z]{2,8}", tail):
            s = tail
    # 必须带数字才剥，避免“袋泡红茶”被削成“泡红茶”
    s = re.sub(rf"^[一两二三四五六七八九十半]\s*(?:{UNITS})\s*", "", s).strip()
    return s


def extract_calc_name(item: str) -> tuple:
    """从条目提取纯食材名：去括号备注 → 去规格描述 → =/: 截断 → 去描述词/"的"前缀 → 数字截断 → 逗号截断"""
    optional = "可选" in item
    s = re.sub(r"[（(][^）)]*[）)]", " ", item)
    s = re.sub(r"[（(][^）)]*$", " ", s)
    s = SPEC_DESC_RE.sub("", s)
    s = re.split(r"[=：:]", s)[0]
    s = strip_descriptive_noise(s)
    cut = re.search(rf"\d|[一二两三四五六七八九十半](?={UNITS})", s)
    if cut:
        if cut.start() == 0:
            # 形如 "125ml 淡奶油"：用量在前，名字在后
            m = re.match(rf"\d+(?:\.\d+)?\s*(?:{UNITS})\s*", s)
            s = s[m.end():] if m else ""
        else:
            s = s[:cut.start()]
    s = re.sub(r"\*\s*份数.*$", "", s)
    s = re.sub(r"\*注.*$", "", s)
    s = re.split(r"[，,。;；、/]", s)[0]
    name = s.strip(" *-+")
    name = name.replace("*", "")
    name = re.sub(r"数量$", "", name).strip()
    return name, optional


NOTE_PREFIXES = ("注", "如", "若", "建议", "尽量", "推荐", "部分情况", "可根据", "每份")

# 含这些短语的列表行是说明性散文（不是食材条目），整行丢弃
PROSE_LINE_RE = re.compile(r"约需要|可以食用|可以选择|可以使用|计划制作")

# 名字里含这些短语的必是说明文字，不是食材名（如“人可以食用”）
# 注意：不要放“食用”。重击食用油的教训——它会把“食用油”“食用盐”全否决
REJECT_WORDS = ("可以", "需要", "建议", "计划", "约需")


def is_prose_line(item: str) -> bool:
    return bool(PROSE_LINE_RE.search(re.sub(r"[（(][^）)]*[）)]", "", item)))


def is_valid_ingredient_name(name: str) -> bool:
    if not name or len(name) > 12:
        return False
    if any(p in name for p in "：:。，、？！的"):
        return False
    if any(w in name for w in REJECT_WORDS):
        return False
    if name[0].isdigit():
        return False
    if re.match(rf"^\d+\s*(?:{UNITS})$", name):
        return False
    if name.startswith(NOTE_PREFIXES):
        return False
    return True


# ---------- 食材名清洗 ----------

# 规格描述：从名字里剥掉，只留食材本身
SPEC_DESC_RE = re.compile(
    r"拳头大小|拳头大|手指头大小|手指头大|手指大小|大小不限|品牌不限|中等个头"
    r"|约\s*\d+(?:\.\d+)?\s*(?:cm|厘米|mm|毫米)?\s*大"
    r"|整包[^0-9]*约为?"
)

# 名字尾巴混入的量词（有真实食材以这些字结尾的已剔除：头/条/片/根/块）
TAIL_MEASURE = ("两", "个", "只", "颗", "粒", "瓣", "枚", "串", "朵")

# 以上述字结尾但属于真实食材名的，不剥尾巴
TAIL_KEEP_SUFFIX = ("豆瓣",)

NOTE_SUFFIX_RE = re.compile(r"\s*(根据口味|按口味|视口味|根据个人喜好).*$")
TAIL_WORD_RE = re.compile(r"(适量|少许|若干|总共|共)$")

CLEAN_STATS = {"renamed": 0, "split": 0, "dropped_tools": 0, "dropped_junk": 0,
               "dropped_desc": 0, "dropped_invalid": 0, "promoted_main": 0,
               "examples": []}
MANUAL_REVIEW = []  # (菜谱, 食材名, 原因)，最多报 20 条


def clean_tail(name: str) -> str:
    """去尾巴：备注短语 -> 规格描述 -> 描述词/"的"前缀 -> 适量/少许/总共 -> 尾部量词"""
    s = NOTE_SUFFIX_RE.sub("", name).strip()
    s = SPEC_DESC_RE.sub("", s).strip()
    s = strip_descriptive_noise(s)
    s = TAIL_WORD_RE.sub("", s).strip()
    if len(s) > 2 and s.endswith(TAIL_MEASURE) and not s.endswith(TAIL_KEEP_SUFFIX):
        s = s[:-1]
    s = re.sub(r"\s*半$", "", s).strip()
    return s


def is_tool_name(name: str) -> bool:
    """工具名判断（真实食材例外：火锅底料/二锅头/香锅调料等）"""
    if any(x in name for x in TOOL_EXCEPTIONS):
        return False
    return any(k in name for k in TOOL_KEYWORDS)


SPLIT_RE = re.compile(r"^([一-龥]{1,6}?)(?:和|与|、)([一-龥]{1,6}?)$")
SPLIT_BAN = ("大小", "个头", "的", "锅", "适量", "口味", "碎", "汁")


def try_split_pair(name: str):
    """明显是两种食材才拆，否则返回 None"""
    m = SPLIT_RE.match(name)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if any(x in a or x in b for x in SPLIT_BAN):
        return None
    return [a, b]


def postprocess_ingredients(ingredients: list, recipe_name: str) -> list:
    """清洗 + 拆分 + 去工具 + 合并重复，返回新列表"""
    result = {}
    for ing in ingredients:
        raw_name = ing["name"]
        cleaned = clean_tail(raw_name)
        parts = try_split_pair(cleaned)
        if parts:
            CLEAN_STATS["split"] += 1
            kept = [p for p in (clean_tail(x) for x in parts)
                    if is_valid_ingredient_name(p) and not is_tool_name(p)]
            CLEAN_STATS["dropped_tools"] += len(parts) - len(kept)
            if kept:
                CLEAN_STATS["examples"].append((raw_name, " + ".join(kept)))
            for part in kept:
                merge_ingredient(result, dict(ing, name=part,
                                              amount_per_serving=None, unit=None))
            continue
        # 工具不是食材，整条丢弃
        if is_tool_name(cleaned):
            CLEAN_STATS["dropped_tools"] += 1
            continue
        # 原文小标题词 / 自来水说法
        if cleaned in JUNK_INGREDIENT_NAMES:
            CLEAN_STATS["dropped_junk"] += 1
            continue
        # 整条只是描述词（一般/新鲜/未过期…）
        if cleaned in DESC_ONLY:
            CLEAN_STATS["dropped_desc"] += 1
            continue
        # 拆不了：含 和/与/、 的进人工确认
        if any(sep in cleaned for sep in ("和", "与", "、")):
            add_manual(recipe_name, raw_name, "疑似多种食材但拆不开")
        if cleaned != raw_name:
            CLEAN_STATS["renamed"] += 1
            if len(CLEAN_STATS["examples"]) < 50:
                CLEAN_STATS["examples"].append((raw_name, cleaned))
        # 清洗后为空或不合法的（原是备注行），直接丢弃
        if not is_valid_ingredient_name(cleaned):
            CLEAN_STATS["dropped_invalid"] += 1
            continue
        if re.search(r"大小|个头|适中|\d", cleaned):
            add_manual(recipe_name, cleaned, "名字残留规格描述")
        merge_ingredient(result, dict(ing, name=cleaned))
    # 小标题（工具/主料/辅料）被丢掉后可能整道菜没有主料：把第一个真食材提升为主料
    items = list(result.values())
    if items and not any(i["is_main"] for i in items):
        items[0]["is_main"] = True
        CLEAN_STATS["promoted_main"] += 1
    return items


def merge_ingredient(bucket: dict, entry: dict) -> None:
    name = entry["name"]
    if name in bucket:
        old = bucket[name]
        if old["amount_per_serving"] is None and entry["amount_per_serving"] is not None:
            old["amount_per_serving"] = entry["amount_per_serving"]
            old["unit"] = entry["unit"]
        old["optional"] = old["optional"] or entry["optional"]
        old["is_main"] = old["is_main"] or entry["is_main"]
    else:
        bucket[name] = entry


def add_manual(recipe_name: str, ingredient_name: str, reason: str) -> None:
    if len(MANUAL_REVIEW) < 20:
        MANUAL_REVIEW.append((recipe_name, ingredient_name, reason))


# ---------- 口味标签 ----------

SPICY_RE = re.compile(r"辣椒|干辣椒|小米辣|朝天椒|线椒|剁椒|辣椒酱|老干妈|花椒|麻椒|麻辣|香辣")
SOUR_RE = re.compile(r"醋|陈醋|白醋|柠檬|酸菜|酸豆角|泡菜|山楂|糖醋|酸辣")
SWEET_NAME_RE = re.compile(r"糖醋|蜜汁|拔丝")
SWEET_INGREDIENTS = ("冰糖", "蜂蜜", "炼乳")
HEAVY_METHOD_RE = re.compile(r"红烧|麻辣|干锅|油炸|酱爆")
HEAVY_ING_RE = re.compile(r"豆瓣酱|辣椒酱|老干妈")
LIGHT_METHOD_RE = re.compile(r"清蒸|白灼|清汤|清炒")
LIGHT_BAN_RE = re.compile(r"辣椒|花椒|辣椒酱")
HEAVY_SOY_RE = re.compile(r"大量.{0,6}(酱油|蚝油)")
SAVORY_RE = re.compile(r"酱油|生抽|老抽|蚝油|豆豉")

TAG_ORDER = ("辣", "酸", "甜", "重口", "清淡", "咸鲜")


def compute_taste_tags(name: str, ingredients: list, steps: list) -> list:
    """有证据才打标：菜名 + 食材名 + 步骤文本。最多 2 个，冲突剔除。"""
    ing_text = " ".join(i["name"] for i in ingredients)
    steps_text = " ".join(steps)
    all_text = f"{name} {ing_text} {steps_text}"
    method_text = f"{name} {steps_text}"

    tags = []
    if SPICY_RE.search(all_text):
        tags.append("辣")
    if SOUR_RE.search(all_text):
        tags.append("酸")
    if SWEET_NAME_RE.search(name) or any(s in ing_text for s in SWEET_INGREDIENTS):
        tags.append("甜")
    if HEAVY_METHOD_RE.search(method_text) or HEAVY_ING_RE.search(ing_text):
        tags.append("重口")
    if LIGHT_METHOD_RE.search(method_text) \
            and not LIGHT_BAN_RE.search(all_text) \
            and not HEAVY_SOY_RE.search(all_text):
        tags.append("清淡")
    if not any(t in tags for t in ("辣", "酸", "甜", "重口")) \
            and SAVORY_RE.search(ing_text):
        tags.append("咸鲜")

    # 冲突：辣/重口 不与 清淡 共存
    if "辣" in tags or "重口" in tags:
        tags = [t for t in tags if t != "清淡"]
    tags.sort(key=TAG_ORDER.index)
    return tags[:2]


def parse_ingredients(sections: dict) -> list:
    required_text = sections.get("必备原料和工具", "")
    calc_text = sections.get("计算", "")

    ingredients = {}

    for item in parse_bullet_items(required_text):
        if is_prose_line(item):
            CLEAN_STATS["dropped_invalid"] += 1
            continue
        name, optional = extract_calc_name(item)
        if name.startswith("可选"):
            name = name.lstrip("选").lstrip("可").strip(" ：:")
            optional = True
        if not is_valid_ingredient_name(name):
            continue
        is_tool = any(k in name for k in TOOL_KEYWORDS)
        amount, unit = parse_amount(item)
        ingredients[name] = {
            "name": name,
            "amount_per_serving": amount,
            "unit": unit,
            "optional": optional,
            "is_main": not is_tool,
        }

    for item in parse_bullet_items(calc_text):
        if is_prose_line(item):
            CLEAN_STATS["dropped_invalid"] += 1
            continue
        name, optional = extract_calc_name(item)
        if not is_valid_ingredient_name(name):
            continue
        amount, unit = parse_amount(item)
        if name in ingredients:
            if amount is not None:
                ingredients[name]["amount_per_serving"] = amount
                ingredients[name]["unit"] = unit
            if optional:
                ingredients[name]["optional"] = True
        else:
            ingredients[name] = {
                "name": name,
                "amount_per_serving": amount,
                "unit": unit,
                "optional": optional,
                "is_main": False,
            }

    return list(ingredients.values())


def parse_steps(sections: dict) -> list:
    op_text = sections.get("操作", "")
    steps = []
    for line in op_text.splitlines():
        m = re.match(r"^\s*(?:[-*+]|\d+[.、)])\s+(.+?)\s*$", line)
        if m:
            steps.append(m.group(1))
    return steps


TOOL_VOCAB = [
    "平底锅", "不粘锅", "炒锅", "铁锅", "不锈钢锅", "砂锅", "高压锅", "电压力锅",
    "电饭煲", "电饭锅", "炖锅", "汤锅", "奶锅", "蒸锅", "电蒸炉", "蒸笼",
    "烤箱", "空气炸锅", "微波炉", "料理机", "榨汁机", "搅拌机", "打蛋器",
    "厨师机", "面包机", "酸奶机", "豆浆机", "破壁机", "模具", "蛋挞模",
    "烤盘", "烤架", "火锅", "煎锅", "铸铁锅", "珐琅锅", "绞肉机", "煮蛋器", "电饼铛",
    "一口大锅",
]
TOOL_RE = re.compile("|".join(map(re.escape, sorted(TOOL_VOCAB, key=len, reverse=True))))
METHOD_TOOL_RULES = (
    ("蒸锅", r"蒸(?!发|馏|汽|气|鱼豉油)"),
    ("炒锅", r"炒"),
    ("平底锅", r"煎"),
    ("烤箱", r"烘焙|烤"),
    ("汤锅", r"煮|炖|煲|熬"),
    ("微波炉", r"微波"),
)
TOOL_SPECIALIZATIONS = {
    "蒸锅": {"蒸笼", "电蒸炉", "电饭煲", "电压力锅", "高压锅", "微波炉"},
    "炒锅": {"铁锅", "不锈钢锅", "铸铁锅", "珐琅锅", "不粘锅", "平底锅", "煎锅", "电饭煲"},
    "平底锅": {"不粘锅", "煎锅", "铸铁锅", "珐琅锅", "电饼铛", "电饭煲"},
    "烤箱": {"空气炸锅", "微波炉", "面包机", "电饭煲"},
    "汤锅": {"砂锅", "高压锅", "电压力锅", "电饭煲", "炖锅", "奶锅", "火锅", "煮蛋器"},
    "模具": {"蛋挞模"},
}


def tool_evidence_text(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*`_]", "", text)
    text = re.sub(r"火锅(?:底料|调料|牛肉卷|丸子)|蒸鱼豉油|烤肉酱|炒熟的", "", text)
    # 明火直接烤（燃气/煤气/灶上转动烤）不等于烤箱
    text = re.sub(r"(?:燃气|煤气灶?|明火|灶台?)[^\n。；;]{0,10}?烤", "", text)
    text = re.sub(r"(?:最好)?(?:不要|不用|无需|不需要|没有|避免)(?:使用|用)?[^，,。；;\n）)]*", "", text)
    return text


def extract_tool_evidence(sections: dict, name: str = "") -> dict:
    sources = [("菜名", name)] + [
        (section, sections.get(section, ""))
        for section in ("必备原料和工具", "计算", "操作")
    ]
    evidence = {}
    methods = []
    for section, raw in sources:
        text = tool_evidence_text(raw)
        for match in TOOL_RE.finditer(text):
            tool = "电饭煲" if match.group() == "电饭锅" else match.group()
            evidence.setdefault(tool, []).append({"section": section, "keyword": match.group()})
        if section != "必备原料和工具":
            methods.append((section, TOOL_RE.sub("", text)))
    explicit = set(evidence)
    for tool, pattern in METHOD_TOOL_RULES:
        for section, text in methods:
            match = re.search(pattern, text)
            if match:
                evidence.setdefault(tool, []).append({"section": section, "keyword": match.group()})
    found = set(evidence)
    # Different steps may explicitly use different appliances; only inferred alternatives are redundant.
    for generic, specific in TOOL_SPECIALIZATIONS.items():
        if generic not in explicit and found & specific:
            evidence.pop(generic, None)
    if "空气炸锅" in evidence:
        evidence.pop("烤箱", None)
    if "电饭煲" in evidence or "砂锅" in evidence:
        evidence.pop("汤锅", None)
    # 微波炉/电饭煲/空气炸锅的"煮"发生在机内，不需要额外汤锅（除非原文明确写了汤锅）
    if "汤锅" not in explicit and any(
            tool in evidence for tool in ("微波炉", "电饭煲", "空气炸锅")):
        evidence.pop("汤锅", None)
    if "蒸笼" in evidence or "电蒸炉" in evidence:
        evidence.pop("蒸锅", None)
    return {tool: evidence[tool] for tool in TOOL_VOCAB if tool in evidence}


def extract_tools(sections: dict, name: str = "") -> list:
    return list(extract_tool_evidence(sections, name))


def filter_cook_tools(raw: str) -> list:
    return list(dict.fromkeys(
        word.strip() for word in re.split(r"[、,，]", raw or "")
        if word.strip() in TOOL_VOCAB
    ))


def parse_recipe(md_path: Path, category_cn: str) -> dict:
    text = md_path.read_text(encoding="utf-8")
    name = md_path.stem

    sections = split_sections(text)

    difficulty = None
    m = re.search(r"难度[：:]\s*(★+)", text)
    if m:
        difficulty = len(m.group(1))

    time_minutes = None
    m = re.search(r"大约[只]?需[要]?\s*(\d+)\s*分钟", text)
    if m:
        time_minutes = int(m.group(1))

    calories = None
    m = re.search(r"预估卡路里[：:]\s*(\d+)\s*大卡", text)
    if m:
        calories = int(m.group(1))

    def macro(pattern):
        match = re.search(pattern, text)
        if not match:
            return None
        value = float(match.group(1))
        return int(value) if value.is_integer() else value

    protein_g = macro(r"蛋白质[：:]\s*([\d.]+)\s*g")
    carbs_g = macro(r"碳水化合物[：:]\s*([\d.]+)\s*g")
    fat_g = macro(r"脂肪[：:]\s*([\d.]+)\s*g")

    cuisine = "西餐" if any(k in name for k in WESTERN_KEYWORDS) else "中餐"

    ingredients = postprocess_ingredients(parse_ingredients(sections), name)
    steps = parse_steps(sections)

    return {
        "id": None,  # 稍后统一生成
        "name": name,
        "category": category_cn,
        "cuisine": cuisine,
        "difficulty": difficulty,
        "time_minutes": time_minutes,
        "calories": calories,
        "protein_g": protein_g,
        "carbs_g": carbs_g,
        "fat_g": fat_g,
        "ingredients": ingredients,
        "steps": steps,
        "tips": parse_bullet_items(sections.get("附加内容", "")),
        "source_path": str(md_path.relative_to(ROOT)).replace("\\", "/"),
        "taste_tags": compute_taste_tags(name, ingredients, steps),
        "tools": extract_tools(sections, name),
        "source": "howtocook",
        "video_url": None,
        "source_url": None,
    }


def main():
    if not DISHES_DIR.exists():
        print(f"错误：找不到 {DISHES_DIR}")
        sys.exit(1)

    recipes = []
    failures = []
    stats = {}

    for cat_dir in sorted(DISHES_DIR.iterdir()):
        if not cat_dir.is_dir() or cat_dir.name == "template":
            continue
        category_cn = CATEGORY_MAP.get(cat_dir.name)
        if category_cn is None:
            continue
        count = 0
        for md_path in sorted(cat_dir.rglob("*.md")):
            try:
                recipe = parse_recipe(md_path, category_cn)
                recipes.append((cat_dir.name, recipe))
                count += 1
            except Exception as e:
                failures.append({"file": str(md_path.relative_to(ROOT)), "reason": repr(e)})
        stats[category_cn] = count

    seen = {}
    for cat_name, recipe in recipes:
        base_id = f"{cat_name}_{recipe['name']}"
        rid = base_id
        n = 2
        while rid in seen:
            rid = f"{base_id}_{n}"
            n += 1
        seen[rid] = True
        recipe["id"] = rid

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump([r for _, r in recipes], f, ensure_ascii=False, indent=2)

    print(f"总共解析成功：{len(recipes)} 道")
    print("各分类数量：")
    for cat, count in stats.items():
        print(f"  {cat}: {count}")
    if failures:
        print(f"失败 {len(failures)} 个：")
        for f_ in failures:
            print(f"  {f_['file']} -> {f_['reason']}")
    else:
        print("失败：0 个")

    # 口味标签统计
    tag_counter = {}
    tag_count_dist = {0: 0, 1: 0, 2: 0}
    for _, r in recipes:
        for t in r["taste_tags"]:
            tag_counter[t] = tag_counter.get(t, 0) + 1
        tag_count_dist[len(r["taste_tags"])] = tag_count_dist.get(len(r["taste_tags"]), 0) + 1
    print("口味标签分布：")
    for t in TAG_ORDER:
        print(f"  {t}: {tag_counter.get(t, 0)} 道")
    print(f"  0 个标签: {tag_count_dist.get(0, 0)} 道，1 个: {tag_count_dist.get(1, 0)} 道，2 个: {tag_count_dist.get(2, 0)} 道")

    # 清洗统计
    print(f"食材名清洗：改名 {CLEAN_STATS['renamed']} 条，拆分 {CLEAN_STATS['split']} 条，"
          f"丢弃工具 {CLEAN_STATS['dropped_tools']} 条，丢弃小标题/水 {CLEAN_STATS['dropped_junk']} 条，"
          f"丢弃纯描述词 {CLEAN_STATS['dropped_desc']} 条，"
          f"丢弃说明文字 {CLEAN_STATS['dropped_invalid']} 条，提升主料 {CLEAN_STATS['promoted_main']} 道")
    if MANUAL_REVIEW:
        print(f"待人工确认（{len(MANUAL_REVIEW)} 条，上限 20）：")
        for rname, iname, reason in MANUAL_REVIEW:
            print(f"  [{rname}] {iname} — {reason}")
    print(f"输出：{OUTPUT}")


if __name__ == "__main__":
    main()
