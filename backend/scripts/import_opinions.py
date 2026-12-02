"""导入观点 JSON（A 的抽取结果）到 t_report / t_view。

用法（在 backend 目录下）：

    # 试运行：只解析校验，不写库
    python -m scripts.import_opinions --input ../data/views/opinions.json --dry-run

    # 正式导入（默认 SQLite；设置 DATABASE_URL 则写 MySQL/企业库）
    python -m scripts.import_opinions --input ../data/views/opinions.json

    # 目录：导入目录下所有 *.json
    python -m scripts.import_opinions --input ../data/views

观点 JSON 格式见 docs/12_观点交付格式.md。
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.services.opinion_importer import (  # noqa: E402
    build_report_meta,
    extract_opinions,
    import_payload,
    normalize_payload,
)


def load_payloads(path: Path):
    if path.is_file():
        files = [path]
    else:
        files = sorted(path.glob("*.json"))
    for file_path in files:
        with file_path.open("r", encoding="utf-8") as fh:
            yield file_path, json.load(fh)


def dry_run(payload) -> dict:
    stats = {"reports": 0, "opinions": 0, "errors": []}
    for index, record in enumerate(normalize_payload(payload)):
        try:
            build_report_meta(record)
            stats["reports"] += 1
            stats["opinions"] += len(extract_opinions(record))
        except Exception as exc:
            stats["errors"].append(f"#{index}: {exc}")
    return stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="观点 JSON 文件或目录")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--create-tables", action="store_true")
    args = parser.parse_args()

    path = Path(args.input).resolve()
    if not path.exists():
        raise SystemExit(f"输入不存在：{path}")

    if not args.dry_run and args.create_tables:
        Base.metadata.create_all(bind=engine)

    total = {"reports": 0, "opinions": 0, "duplicates": 0, "failed": 0}
    all_errors = []
    db = None if args.dry_run else SessionLocal()

    try:
        for file_path, payload in load_payloads(path):
            if args.dry_run:
                stats = dry_run(payload)
                total["reports"] += stats["reports"]
                total["opinions"] += stats["opinions"]
                all_errors.extend(stats["errors"])
            else:
                stats = import_payload(db, payload)
                for key in ("reports", "opinions", "duplicates", "failed"):
                    total[key] += stats[key]
                all_errors.extend(stats.get("errors", []))
            print(f"[{file_path.name}] {stats}")
    finally:
        if db is not None:
            db.close()

    print("\n===== 汇总 =====")
    for key, value in total.items():
        if value:
            print(f"{key:12s} {value}")
    if all_errors:
        print(f"\n错误 {len(all_errors)} 条，前 10：")
        for line in all_errors[:10]:
            print("  -", line)


if __name__ == "__main__":
    main()
