"""报告与观点统一入库（数据模块 → 数据库的契约实现）。

约定：
- 事务边界在本函数内：成功 commit，异常 rollback 后抛出；
- 文件级去重依据 file_hash（数据库唯一约束 + 应用层预检查）；
- 同一报告重复提交时，只补充"新增观点"，已存在的 (variety, horizon, direction) 跳过；
- 置信度 < 0.6 的观点仍入库，但 review_status='pending'；
- 返回本次实际写入的观点条数（不含跳过）。
"""
from datetime import date, datetime
from typing import Iterable, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Institution, Opinion, Report, Variety

VALID_DIRECTIONS = {"BULL", "BEAR", "NEUTRAL", "UNKNOWN"}
VALID_HORIZONS = {"intraday", "short", "medium"}
CONFIDENCE_THRESHOLD = 0.6


def _parse_date(value) -> Optional[date]:
    if isinstance(value, date):
        return value
    if not value:
        return None
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _get_or_create_institution(db: Session, name: str) -> Institution:
    inst = db.query(Institution).filter(Institution.name == name).first()
    if inst:
        return inst
    inst = Institution(name=name, short_name=name[:8])
    db.add(inst)
    db.flush()
    return inst


def _existing_opinion_keys(db: Session, report_id: int) -> set:
    rows = db.query(Opinion.variety_code, Opinion.horizon, Opinion.direction).filter(
        Opinion.report_id == report_id
    ).all()
    return {(r[0], r[1], r[2]) for r in rows}


def import_report(db: Session, report_meta: dict, opinions: Iterable[dict]) -> int:
    """写入一份研报及其观点，返回实际新增的观点条数。

    report_meta 必填：institution、report_date、file_hash
    可选：report_no、title、file_path
    """
    institution = (report_meta.get("institution") or "").strip()
    report_date = _parse_date(report_meta.get("report_date"))
    file_hash = (report_meta.get("file_hash") or "").strip()

    if not institution or not report_date or not file_hash:
        raise ValueError("report_meta 缺少必填字段：institution / report_date / file_hash")

    inserted = 0
    try:
        inst = _get_or_create_institution(db, institution)

        report = db.query(Report).filter(Report.file_hash == file_hash).first()
        if report is None:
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
            try:
                db.flush()
            except IntegrityError:
                # 并发/重复提交：唯一约束兜底，回退后取已存在记录
                db.rollback()
                report = db.query(Report).filter(Report.file_hash == file_hash).one()
                inst = db.query(Institution).filter(Institution.name == institution).one()

        seen = _existing_opinion_keys(db, report.id)

        for item in opinions or []:
            code = (item.get("variety_code") or "").strip().upper()
            direction = (item.get("direction") or "").strip().upper()
            horizon = (item.get("horizon") or "short").strip().lower()

            if not code:
                continue
            if direction not in VALID_DIRECTIONS:
                raise ValueError(f"非法观点方向：{direction!r}（报告 {report.report_no}）")
            if horizon not in VALID_HORIZONS:
                raise ValueError(f"非法观点期限：{horizon!r}（报告 {report.report_no}）")
            if db.query(Variety.code).filter(Variety.code == code).first() is None:
                raise ValueError(f"未知品种代码：{code}（报告 {report.report_no}）")

            key = (code, horizon, direction)
            if key in seen:
                continue

            raw_conf = item.get("confidence")
            confidence = float(raw_conf) if raw_conf is not None else None
            review_status = "auto" if (confidence is None or confidence >= CONFIDENCE_THRESHOLD) else "pending"

            db.add(Opinion(
                report_id=report.id,
                variety_code=code,
                contract_code=item.get("contract_code"),
                horizon=horizon,
                direction=direction,
                raw_direction=item.get("raw_direction"),
                strategy=item.get("strategy"),
                reason=item.get("reason"),
                evidence=item.get("evidence"),
                source_page=item.get("source_page"),
                extraction_method=(item.get("extraction_method") or "AI"),
                confidence=confidence,
                review_status=review_status,
            ))
            seen.add(key)
            inserted += 1

        db.commit()
        return inserted
    except Exception:
        db.rollback()
        raise
