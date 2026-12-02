"""研报与观点入库（契约：后端三人分工 §2）。

约定接口：
    import_report(db, report_meta: dict, opinions: list[dict]) -> int
    - 按 file_hash 关联研报：不存在则创建，已存在则只补新增观点
    - 完全相同的观点不重复写入，返回本次新写入条数
    - 置信度 < 阈值的观点仍入库，review_status='pending'
    - 非法 direction / 未知 variety_code 抛 ValueError 并回滚
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..config import CONFIDENCE_THRESHOLD
from ..models import Institution, Opinion, Report, Variety
from ..schemas.opinion import VALID_DIRECTIONS, normalize_opinion_dict

# 品种字典：与 services/variety_dict 对齐
try:
    from ..services.variety_dict import VALID_VARIETY_CODES as _KNOWN_CODES

    FALLBACK_VARIETY_CODES = set(_KNOWN_CODES)
except Exception:  # pragma: no cover
    FALLBACK_VARIETY_CODES = {
        "RB", "HC", "I", "J", "JM", "FG", "SA",
        "CU", "AL", "ZN", "PB", "NI", "SN", "SS", "AU", "AG",
        "SC", "FU", "BU", "RU", "NR", "EG", "PTA", "MA", "TA",
        "PP", "L", "V", "UR", "PF",
        "M", "Y", "P", "C", "CS", "JD", "LH", "A", "B", "RM", "OI",
        "SR", "CF", "AP", "IF", "IH", "IC", "IM", "T", "TF",
    }


def _parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _get_or_create_institution(db: Session, name: str) -> Institution:
    name = (name or "未知机构").strip()
    inst = db.query(Institution).filter(Institution.name == name).first()
    if inst:
        return inst
    inst = Institution(name=name)
    db.add(inst)
    db.flush()
    return inst


def _validate_direction(raw: Any) -> str:
    direction = str(raw or "").strip().upper()
    if direction not in VALID_DIRECTIONS:
        raise ValueError(f"非法 direction: {raw!r}")
    return direction


def _validate_variety(db: Session, raw: Any) -> str:
    code = str(raw or "").strip().upper()
    if not code:
        raise ValueError("缺少 variety_code")
    codes = {row[0] for row in db.query(Variety.code).all()}
    if codes:
        if code not in codes:
            raise ValueError(f"未知品种代码: {code}")
    elif code not in FALLBACK_VARIETY_CODES:
        raise ValueError(f"未知品种代码: {code}")
    return code


def _opinion_exists(db: Session, report_id: int, data: dict) -> bool:
    """按业务键判断观点是否已存在，避免重复入库。"""

    q = db.query(Opinion).filter(
        Opinion.report_id == report_id,
        Opinion.variety_code == data.get("variety_code"),
        Opinion.horizon == (data.get("horizon") or "short"),
        Opinion.direction == data.get("direction"),
    )
    evidence = data.get("evidence")
    if evidence:
        q = q.filter(Opinion.evidence == evidence)
    return q.first() is not None


def import_report(
    db: Session,
    report_meta: dict,
    opinions: list[dict],
) -> int:
    """写入研报与观点，返回本次新写入观点条数。

    report_meta 必含：institution, report_date, file_hash
    可选：title, report_no, file_path
    """

    if not isinstance(report_meta, dict):
        raise ValueError("report_meta 必须是 dict")

    file_hash = str(report_meta.get("file_hash") or "").strip()
    if not file_hash:
        raise ValueError("缺少 file_hash")

    report_date = _parse_date(report_meta.get("report_date"))
    if report_date is None:
        raise ValueError("缺少合法 report_date")

    # 先校验全部观点，失败则不落库
    normalized: list[dict] = []
    for item in opinions or []:
        if not isinstance(item, dict):
            continue
        direction = _validate_direction(item.get("direction"))
        variety = _validate_variety(db, item.get("variety_code"))
        data = normalize_opinion_dict({**report_meta, **item})
        data["direction"] = direction
        data["variety_code"] = variety
        data.pop("institution", None)
        data.pop("report_date", None)
        data.pop("report_no", None)
        data.pop("title", None)
        data.pop("file_path", None)
        data.pop("file_hash", None)
        normalized.append(data)

    try:
        existing = db.query(Report).filter(Report.file_hash == file_hash).first()
        if existing:
            report = existing
        else:
            inst = _get_or_create_institution(
                db, str(report_meta.get("institution") or "未知机构")
            )
            report = Report(
                institution_id=inst.id,
                report_date=report_date,
                report_no=report_meta.get("report_no"),
                title=report_meta.get("title"),
                file_path=report_meta.get("file_path"),
                file_hash=file_hash,
                parse_status="ok",
            )
            db.add(report)
            db.flush()

        written = 0
        for data in normalized:
            if _opinion_exists(db, report.id, data):
                continue
            confidence = float(data.get("confidence") or 0)
            review_status = data.get("review_status") or (
                "pending" if confidence < CONFIDENCE_THRESHOLD else "auto"
            )
            db.add(
                Opinion(
                    report_id=report.id,
                    variety_code=data.get("variety_code"),
                    contract_code=data.get("contract_code"),
                    horizon=data.get("horizon") or "short",
                    direction=data.get("direction"),
                    raw_direction=data.get("raw_direction"),
                    strategy=data.get("strategy"),
                    reason=data.get("reason"),
                    evidence=data.get("evidence"),
                    source_page=data.get("source_page"),
                    extraction_method=data.get("extraction_method") or "AI",
                    confidence=confidence,
                    review_status=review_status,
                )
            )
            written += 1

        db.commit()
        return written
    except Exception:
        db.rollback()
        raise
