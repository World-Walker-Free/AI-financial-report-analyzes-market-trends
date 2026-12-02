"""按库内研报日期重算 t_daily_sentiment 快照。

用法：python -m scripts.rebuild_sentiment
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import DailySentiment, Report  # noqa: E402
from app.services.sentiment import rebuild_day  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def main() -> int:
    db = SessionLocal()
    try:
        dates = sorted(
            r[0] for r in db.query(Report.report_date).distinct().all() if r[0]
        )
        if not dates:
            log("[ERR] t_report 无数据，请先导入")
            return 1
        log(f"[1/2] 研报日期 {dates[0]} ~ {dates[-1]}，共 {len(dates)} 天")

        total = 0
        for d in dates:
            n = rebuild_day(db, d)
            total += n
            log(f"  rebuild {d} -> {n} 行")

        log(f"[2/2] 快照写入完成，累计 {total} 行")
        log(f"t_daily_sentiment = {db.query(DailySentiment).count()}")

        log("===== RB 抽样 =====")
        rows = db.execute(
            text(
                "SELECT trade_date, bull_count, bear_count, flat_count, "
                "institution_count, consensus_index "
                "FROM t_daily_sentiment WHERE variety_code='RB' "
                "ORDER BY trade_date"
            )
        ).fetchall()
        for row in rows:
            log(str(row))
        log(f"RB 快照 {len(rows)} 天")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
