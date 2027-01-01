# -*- coding: utf-8 -*-
"""更新 prices.json 里的央视/农业部 28 种蔬菜均价。

只动 cctv 字段（as_of 和 25 种食材基准价一个字不动）。
用法: python scripts/update_prices.py [--dry-run]
"""
import argparse
import json
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRICES_PATH = ROOT / "data" / "prices.json"
LOG_PATH = ROOT / "data" / "price_update.log"
TODAY = date.today()

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TITLE_RE = re.compile(
    r"(\d{1,2})月(\d{1,2})日[：:]\s*[“\"]农产品批发价格200指数[”\"].{0,30}?(?:上升|下降|持平)")
VEG_RE = re.compile(r"重点监测的28种蔬菜平均价格为\s*([\d.]+)\s*元/公斤")
MEAT_RE = {
    "猪肉": re.compile(r"猪肉平均价格为\s*([\d.]+)\s*元/公斤"),
    "牛肉": re.compile(r"牛肉\s*([\d.]+)\s*元/公斤"),
    "羊肉": re.compile(r"羊肉\s*([\d.]+)\s*元/公斤"),
    "鸡蛋": re.compile(r"鸡蛋\s*([\d.]+)\s*元/公斤"),
    "白条鸡": re.compile(r"白条鸡\s*([\d.]+)\s*元/公斤"),
}

MOA_HOME = "https://www.moa.gov.cn/"
MOA_LIST = "https://www.moa.gov.cn/xw/zxfb/"


def bing_search_url() -> str:
    q = urllib.parse.quote("农产品批发价格200指数 28种蔬菜平均价格")
    return f"https://cn.bing.com/search?q={q}"


def log(line: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def resolve(base: str, href: str) -> str:
    if href.startswith("./"):
        return base + href[2:]
    if href.startswith("/"):
        return "https://www.moa.gov.cn" + href
    return href


def title_date(y: int, m: int, d: int) -> str:
    """公告标题里的月日 -> YYYY-MM-DD；跨年时退回上一年"""
    year = TODAY.year
    try:
        dt = date(year, m, d)
    except ValueError:
        return ""
    if dt > TODAY:
        dt = date(year - 1, m, d)
    return dt.isoformat()


def find_candidates(html: str, base: str) -> list:
    """从列表页找匹配固定标题格式的文章链接，按出现顺序返回 [(date, url, title)]"""
    out = []
    for m in re.finditer(r"<a[^>]+href=['\"]([^'\"]+)['\"][^>]*>(.*?)</a>", html, re.S):
        href, text = m.group(1), re.sub(r"<[^>]+>", "", m.group(2)).strip()
        tm = TITLE_RE.search(text)
        if not tm:
            continue
        d = title_date(TODAY.year, int(tm.group(1)), int(tm.group(2)))
        if d:
            out.append((d, resolve(base, href), text[:60]))
    return out


def parse_article(html: str) -> dict:
    text = re.sub(r"<script[\s\S]*?</script>", " ", html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    m = VEG_RE.search(text)
    if not m:
        return {}
    data = {"veg_avg_28": float(m.group(1)), "meats": {}}
    for name, rx in MEAT_RE.items():
        mm = rx.search(text)
        if mm:
            data["meats"][name] = float(mm.group(1))
    return data


def collect_newest():
    """依次尝试数据源，返回 (source_label, date, url, parsed)；找不到返回 ('', '', '', {})"""
    sources = [
        ("农业农村部官网-首页", MOA_HOME),
        ("农业农村部官网-最新发布", MOA_LIST),
        ("Bing 转载检索", bing_search_url()),
    ]
    errors = []
    for label, page in sources:
        try:
            html = fetch(page)
            cands = find_candidates(html, page)
            if not cands:
                errors.append(f"{label}: 页面未找到目标标题")
                continue
            cands.sort(key=lambda x: x[0], reverse=True)
            newest = cands[0]
            art = fetch(newest[1])
            parsed = parse_article(art)
            if not parsed:
                errors.append(f"{label}: 正文未解析到蔬菜均价（{newest[1]}）")
                continue
            return label, newest[0], newest[1], parsed
        except Exception as e:
            errors.append(f"{label}: {type(e).__name__} {e}")
    print("数据源全部失败：")
    for e in errors:
        print(" -", e)
    log("失败 " + "；".join(errors))
    sys.exit(1)


def write_atomic(payload: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(PRICES_PATH.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, PRICES_PATH)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    parser = argparse.ArgumentParser(description="更新 prices.json 的央视蔬菜均价")
    parser.add_argument("--dry-run", action="store_true", help="只打印将写入的内容，不写文件")
    args = parser.parse_args()

    table = json.loads(PRICES_PATH.read_text(encoding="utf-8"))
    cctv = table.get("cctv") or {}
    current_date = cctv.get("date") or ""

    source, art_date, art_url, parsed = collect_newest()
    print(f"数据源: {source}")
    print(f"公告日期: {art_date}（当前表内日期: {current_date}）")
    print(f"28种蔬菜均价: {parsed['veg_avg_28']} 元/公斤"
          + (f"；其他: {parsed['meats']}" if parsed.get("meats") else ""))

    if date.fromisoformat(art_date) < TODAY:
        print("今日公告未出，使用最新一期公告")

    if current_date and art_date <= current_date:
        print("已是最新，无需更新")
        return

    new_cctv = {
        "veg_avg_28": parsed["veg_avg_28"],
        "date": art_date,
        "previous": cctv.get("veg_avg_28"),
        "previous_date": current_date or None,
    }
    if parsed.get("meats"):
        new_cctv["meats"] = parsed["meats"]

    new_table = dict(table)
    new_table["cctv"] = new_cctv

    changed = {
        "veg_avg_28": (cctv.get("veg_avg_28"), new_cctv["veg_avg_28"]),
        "date": (cctv.get("date"), new_cctv["date"]),
        "previous": (cctv.get("previous"), new_cctv["previous"]),
        "previous_date": (cctv.get("previous_date"), new_cctv["previous_date"]),
    }
    print("将写入 cctv：")
    for k, (old, new) in changed.items():
        print(f"  {k}: {old!r} -> {new!r}")
    if parsed.get("meats"):
        print(f"  meats: {parsed['meats']}")

    if args.dry_run:
        print("[dry-run] 未写文件")
        return

    write_atomic(new_table)
    check = json.loads(PRICES_PATH.read_text(encoding="utf-8"))
    if check.get("cctv", {}).get("date") != art_date:
        log("失败 写入后校验不一致")
        print("写入后校验失败")
        sys.exit(1)
    if check.get("as_of") != table.get("as_of") or check.get("prices") != table.get("prices"):
        log("失败 写入误改了 prices/as_of")
        print("写入校验失败：prices/as_of 被改动")
        sys.exit(1)
    log(f"成功 更新至 {art_date} veg_avg_28={parsed['veg_avg_28']}（来源: {source}）")
    print(f"已更新 {PRICES_PATH}")


if __name__ == "__main__":
    main()
