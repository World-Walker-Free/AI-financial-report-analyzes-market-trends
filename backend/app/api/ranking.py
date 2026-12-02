"""品种排行：按一致性预期指数排序。

日期规则：非交易日回退到不晚于请求日期的最近一个有排行数据的交易日。
返回结构（沿用项目 {code,msg,data} 约定）：
    {code: 0, msg: "success", date: "2024-03-22", data: [ ... ]}
- data 与原实现一致，仍为排行榜数组，内部字段不变；
- date 是与 data 同级的实际数据日期，无数据时为 null。
"""
from datetime import date as date_cls

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import DailySentiment, Variety
from ..repositories import sentiment_repository
from ..schemas.response import ok

router = APIRouter(tags=["ranking"])


@router.get("/ranking")
def ranking(
    date: str = Query(None),
    type: str = Query("bull", pattern="^(bull|bear)$"),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    requested = date_cls.fromisoformat(date) if date else None

    # 只认有指数（有排行意义）的交易日
    trade_date = sentiment_repository.latest_date_on_or_before(
        db, variety_code=None, on_or_before=requested, require_index=True
    )
    requested_str = requested.isoformat() if requested else None

    if not trade_date:
        return ok([], date=None, requestedDate=requested_str)

    q = (
        db.query(DailySentiment, Variety.name)
        .outerjoin(Variety, DailySentiment.variety_code == Variety.code)
        .filter(
            DailySentiment.trade_date == trade_date,
            DailySentiment.consensus_index.isnot(None),
        )
    )
    q = q.order_by(
        DailySentiment.consensus_index.desc() if type == "bull" else DailySentiment.consensus_index.asc()
    )
    rows = q.limit(limit).all()

    items = [
        {
            "variety": s.variety_code,
            "name": name or s.variety_code,
            "consensusIndex": float(s.consensus_index),
            "institutionCount": s.institution_count,
        }
        for s, name in rows
    ]

    return ok(items, date=trade_date.isoformat(), requestedDate=requested_str)
