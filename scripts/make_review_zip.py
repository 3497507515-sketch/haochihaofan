# -*- coding: utf-8 -*-
"""打包发评审用的压缩包：python scripts/make_review_zip.py

生成 haochihaofan-review.zip（项目根目录，覆盖旧包）。
超过 25MB 会打印警告并列出最大的 10 个文件，退出码 1。
"""
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "haochihaofan-review.zip"
LIMIT_MB = 25

INCLUDE_DIRS = [
    "backend",
    "frontend/src",
    "scripts",
]
INCLUDE_FILES = [
    "frontend/package.json",
    "frontend/index.html",
    "frontend/vite.config.js",
    "data/recipes.json",
    "data/prices.json",
    "data/pick_tips.json",
    "data/price_update.log",
    "data/haochihaofan.db",
    "README.md",
]

EXCLUDE_DIR_NAMES = {"node_modules", "HowToCook", ".git", "dist",
                     "__pycache__", ".venv"}
EXCLUDE_SUFFIXES = {".pyc"}


def should_skip(path: Path) -> bool:
    if path.name == OUTPUT.name:
        return True
    if path.suffix in EXCLUDE_SUFFIXES:
        return True
    return any(part in EXCLUDE_DIR_NAMES for part in path.parts)


def collect_files() -> list:
    files = []
    missing = []
    for d in INCLUDE_DIRS:
        base = ROOT / d
        if not base.exists():
            missing.append(d)
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [x for x in dirnames if x not in EXCLUDE_DIR_NAMES]
            for name in filenames:
                p = Path(dirpath) / name
                if should_skip(p):
                    continue
                files.append(p)
    for f in INCLUDE_FILES:
        p = ROOT / f
        if p.exists():
            files.append(p)
        else:
            missing.append(f)
    if missing:
        print(f"注意：以下路径不存在，已跳过：{', '.join(missing)}")
    return sorted(set(files))


def main() -> int:
    files = collect_files()
    with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(ROOT).as_posix())

    size_mb = round(OUTPUT.stat().st_size / 1024 / 1024, 1)
    print(f"打了 {len(files)} 个文件")
    print(f"zip 一共 {size_mb} MB")
    print(f"输出文件：{OUTPUT}")

    if size_mb > LIMIT_MB:
        print(f"超过 {LIMIT_MB}MB，发不出去")
        with zipfile.ZipFile(OUTPUT) as zf:
            biggest = sorted(zf.infolist(), key=lambda i: i.file_size, reverse=True)[:10]
        print("最大的 10 个文件：")
        for info in biggest:
            mb = info.file_size / 1024 / 1024
            print(f"  {info.filename}  {mb:.1f} MB")
        return 1

    print("可以发了")
    return 0


if __name__ == "__main__":
    sys.exit(main())
