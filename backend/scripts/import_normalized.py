"""把标准化研报（data/normalized）导入数据库。

用法（在 backend 目录下）：

    # 试运行，不写库
    python -m scripts.import_normalized --data-dir ../data/normalized --dry-run --limit 20

    # 正式导入（默认 SQLite；设置 DATABASE_URL 则写 MySQL）
    python -m scripts.import_normalized --data-dir ../data/normalized

    # 指定观点文件目录（A 的抽取结果，每个 JSON 一个列表）
    python -m scripts.import_normalized --data-dir ../data/normalized --opinions-dir ../data/views

约定：
- 只导入 processing_status == "SUCCESS" 的报告；
- 文件级去重依据 file_hash，重复报告不重复创建，只补充新增观点；
- 报告可没有观点（观点条数单独统计）；
- 失败的单个报告不中断整体，最后输出失败清单。
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Report  # noqa: E402
from app.repositories.import_service import import_report  # noqa: E402


def build_meta(report: dict, file_path: Path, data_root: Path) -> dict:
    """标准化 JSON → import_report 的 report_meta。"""
    stem = file_path.stem  # 一德期货_232410_2__html
    parts = stem.split("_")
    report_no = parts[1] if len(parts) > 1 else stem

    source_path = (report.get("source_path") or "").replace("\\", "/")
    # 不把 Windows 绝对路径写进库，保留 data1/data2 起的相对路径
    for marker in ("data1/", "data2/"):
        idx = source_path.find(marker)
        if idx >= 0:
            source_path = source_path[idx:]
            break
    else:
        source_path = file_path.relative_to(data_root).as_posix()

    return {
        "institution": report.get("institution"),
        "report_date": report.get("report_date"),
        "report_no": report_no,
        "title": report.get("title"),
        "file_path": source_path,
        "file_hash": report.get("file_hash"),
    }


def load_opinions(opinions_dir: Path, meta: dict) -> list:
    if not opinions_dir or not opinions_dir.is_dir():
        return []
    for key in (meta.get("file_hash"), meta.get("report_no")):
        if not key:
            continue
        candidate = opinions_dir / f"{key}.json"
        if candidate.is_file():
            with candidate.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else data.get("opinions", [])
    return []


def iter_reports(data_dir: Path):
    for folder in ("data1", "data2"):
        folder_path = data_dir / folder
        if not folder_path.is_dir():
            raise FileNotFoundError(f"缺少目录：{folder_path}")
        for file_path in sorted(folder_path.rglob("*.json")):
            with file_path.open("r", encoding="utf-8") as fh:
                report = json.load(fh)
            if report.get("processing_status") != "SUCCESS":
                continue
            yield file_path, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="../data/normalized")
    parser.add_argument("--opinions-dir", default="")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 份，0 表示全部")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--create-tables", action="store_true", help="SQLite 环境自动建表")
    args = parser.parse_args()

    data_dir = Path(args.data_dir).resolve()
    opinions_dir = Path(args.opinions_dir).resolve() if args.opinions_dir else None

    if args.create_tables:
        Base.metadata.create_all(bind=engine)

    stats = Counter()
    failures = []
    reports_seen = set()

    db = SessionLocal()
    try:
        for file_path, report in iter_reports(data_dir):
            if args.limit and stats["scanned"] >= args.limit:
                break
            stats["scanned"] += 1
            meta = build_meta(report, file_path, data_dir)
            opinions = load_opinions(opinions_dir, meta)
            stats["reports_ok"] += 1

            existed = meta["file_hash"] and db.query(Report).filter(
                Report.file_hash == meta["file_hash"]
            ).first()
            if existed:
                stats["duplicates"] += 1

            if args.dry_run:
                stats["would_import_opinions"] += len(opinions)
                continue

            try:
                n = import_report(db, meta, opinions)
                stats["opinions_inserted"] += n
                if not existed:
                    stats["reports_inserted"] += 1
            except Exception as exc:  # 单份失败不中断
                failures.append(f"{file_path.name}: {exc}")
                stats["failed"] += 1

            if stats["scanned"] % 200 == 0:
                print(f"  ... scanned={stats['scanned']} opinions={stats['opinions_inserted']}")
    finally:
        db.close()

    print("\n===== 汇总 =====")
    for key in (
        "scanned", "reports_ok", "reports_inserted", "duplicates",
        "opinions_inserted", "failed", "would_import_opinions",
    ):
        if stats.get(key):
            print(f"{key:24s} {stats[key]}")

    if failures:
        print(f"\n失败 {len(failures)} 份，前 10 条：")
        for line in failures[:10]:
            print("  -", line)


if __name__ == "__main__":
    main()
