"""把 opinions_import.json 正式写入当前 DATABASE_URL（MySQL）。

用法（backend 目录）：
    python -m scripts.import_grouped_opinions
    python -m scripts.import_grouped_opinions --input ../data/views/opinions_import.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import DATABASE_URL  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Institution, Opinion, Report, Variety  # noqa: E402
from app.services.opinion_importer import import_payload  # noqa: E402
from app.services.variety_dict import ensure_variety_rows  # noqa: E402

DEFAULT_IN = Path(__file__).resolve().parents[2] / "data" / "views" / "opinions_import.json"


def log(msg: str) -> None:
    print(msg, flush=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="导入分组观点到 MySQL")
    parser.add_argument("--input", type=Path, default=DEFAULT_IN)
    args = parser.parse_args(argv)

    if not args.input.is_file():
        log(f"[ERR] 输入不存在：{args.input}")
        return 1

    target = DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL
    log(f"[1/4] 目标库：{target}")

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        log("[ERR] 输入应为报告数组")
        return 1
    log(f"[2/4] 待导入报告 {len(payload)} 份")

    db = SessionLocal()
    try:
        added = ensure_variety_rows(db)
        log(f"[3/4] 品种字典就绪（新增 {added}），开始写库 ...")

        t0 = time.perf_counter()
        total = {"reports": 0, "opinions": 0, "duplicates": 0, "failed": 0}
        errors: list[str] = []
        step = max(1, len(payload) // 20)

        for i, rec in enumerate(payload, 1):
            stats = import_payload(db, [rec])
            for key in total:
                total[key] += stats.get(key, 0)
            errors.extend(stats.get("errors") or [])
            if i % step == 0 or i == len(payload):
                elapsed = time.perf_counter() - t0
                speed = i / elapsed if elapsed > 0 else 0
                remain = (len(payload) - i) / speed if speed > 0 else 0
                log(
                    f"  进度 {i}/{len(payload)} ({i * 100 // len(payload)}%)  "
                    f"报告 {total['reports']}  观点 {total['opinions']}  "
                    f"失败 {total['failed']}  耗时 {elapsed:.1f}s  "
                    f"剩余约 {remain:.0f}s"
                )

        log("[4/4] 写库完成")
        log("===== 导入汇总 =====")
        log(json.dumps(total, ensure_ascii=False, indent=2))
        if errors:
            log(f"错误 {len(errors)} 条，前 10：")
            for line in errors[:10]:
                log(f"  - {line}")

        log("===== 库内核对 =====")
        log(f"t_institution  {db.query(Institution).count()}")
        log(f"t_variety      {db.query(Variety).count()}")
        log(f"t_report       {db.query(Report).count()}")
        log(f"t_view         {db.query(Opinion).count()}")
        log(
            "pending        "
            f"{db.query(Opinion).filter(Opinion.review_status == 'pending').count()}"
        )
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
