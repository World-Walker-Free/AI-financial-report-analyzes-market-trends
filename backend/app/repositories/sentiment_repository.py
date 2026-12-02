"""每日快照数据访问。"""
from sqlalchemy.orm import Session

from ..models import DailyPrice, DailySentiment, Variety


def get_snapshot(db: Session, variety_code: str, trade_date):
    return (
        db.query(DailySentiment)
        .filter(
            DailySentiment.variety_code == variety_code,
            DailySentiment.trade_date == trade_date,
        )
        .first()
    )


def latest_date(db: Session, variety_code: str = None):
    q = db.query(DailySentiment.trade_date)
    if variety_code:
        q = q.filter(DailySentiment.variety_code == variety_code)
    row = q.order_by(DailySentiment.trade_date.desc()).first()
    return row[0] if row else None


def latest_date_on_or_before(db: Session, variety_code: str = None,
                             on_or_before=None, require_index: bool = False):
    """不晚于指定日期的最近一个有数据的交易日（非交易日回退）。

    - variety_code 为空：跨品种取最近有数据的一天（排行用）；
    - require_index=True：只认 consensus_index 不为空的日子（排行用）；
    - on_or_before 为空：直接取最新一天。
    """
    q = db.query(DailySentiment.trade_date)
    if variety_code:
        q = q.filter(DailySentiment.variety_code == variety_code)
    if require_index:
        q = q.filter(DailySentiment.consensus_index.isnot(None))
    if on_or_before is not None:
        q = q.filter(DailySentiment.trade_date <= on_or_before)
    row = q.order_by(DailySentiment.trade_date.desc()).first()
    return row[0] if row else None


def price_map(db: Session, variety_code: str, start, end):
    rows = (
        db.query(DailyPrice)
        .filter(
            DailyPrice.variety_code == variety_code,
            DailyPrice.trade_date >= start,
            DailyPrice.trade_date <= end,
        )
        .all()
    )
    return {r.trade_date: (float(r.close_price) if r.close_price is not None else None) for r in rows}
