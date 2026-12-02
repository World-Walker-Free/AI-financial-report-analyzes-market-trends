"""当日机构观点明细（看多/看空/看平三栏）。

日期规则与 overview 完全一致：非交易日回退到最近一个有快照的交易日，
返回的 date 是实际交易日。
"""
from datetime import date as date_cls

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..config import CONFIDENCE_THRESHOLD
from ..database import get_db
from ..models import Institution, Opinion, Report
from ..repositories import sentiment_repository
from ..schemas.response import ok

router = APIRouter(tags=["views"])

VALID = ("BULL", "BEAR", "NEUTRAL")
EMPTY = {"date": None, "variety": "", "total": 0, "groups": {"bull": [], "bear": [], "flat": []}}


@router.get("/views")
def views(
    variety: str = Query("RB"),
    date: str = Query(None),
    db: Session = Depends(get_db),
):
    requested = date_cls.fromisoformat(date) if date else None

    # 与 overview 同一套回退规则，保证两个接口落在同一天
    trade_date = sentiment_repository.latest_date_on_or_before(db, variety, requested)
    if not trade_date:
        data = dict(EMPTY)
        data["variety"] = variety
        data["requestedDate"] = requested.isoformat() if requested else None
        return ok(data)

    rows = (
        db.query(Opinion, Report, Institution)
        .join(Report, Opinion.report_id == Report.id)
        .join(Institution, Report.institution_id == Institution.id)
        .filter(
            Report.report_date == trade_date,
            Opinion.variety_code == variety,
            Opinion.confidence >= CONFIDENCE_THRESHOLD,
            Opinion.direction.in_(VALID),
        )
        .all()
    )

    # 同机构同品种同日去重，取置信度最高的一条
    best = {}
    for op, rep, inst in rows:
        conf = float(op.confidence or 0)
        if inst.id not in best or conf > best[inst.id][0]:
            best[inst.id] = (conf, op, rep, inst)

    groups = {"bull": [], "bear": [], "flat": []}
    key_map = {"BULL": "bull", "BEAR": "bear", "NEUTRAL": "flat"}
    for conf, op, rep, inst in best.values():
        groups[key_map[op.direction]].append({
            "institution": inst.name,
            "title": rep.title or rep.report_no or "",
            "confidence": conf,
            "direction": op.direction,
            "horizon": op.horizon,
            "reason": op.reason,
            "evidence": op.evidence,
            "sourceUrl": f"/api/v1/reports/{rep.id}/source" if rep.file_path else "",
            "reportId": rep.report_no or str(rep.id),
        })

    total = sum(len(v) for v in groups.values())
    return ok({
        "date": trade_date.isoformat(),
        "requestedDate": requested.isoformat() if requested else None,
        "variety": variety,
        "total": total,
        "groups": groups,
    })
