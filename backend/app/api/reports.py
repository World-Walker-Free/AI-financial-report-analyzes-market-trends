"""研报详情与原文溯源。"""
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import REPORT_DATA_ROOT
from ..database import get_db
from ..models import Institution, Opinion, Report
from ..schemas.response import ok

router = APIRouter(tags=["reports"])

# file_path 存的是标准化 JSON 文件名，例如 xxx__html.json / xxx__pdf.json；
# 原始 HTML/PDF 在 REPORT_DATA_ROOT/YYYYMMDD/ 下，文件名去掉 __html/__pdf 后缀。
_SOURCE_CACHE = {}


def _resolve_source(report: Report) -> Path | None:
    if not report.file_path:
        return None
    name = Path(report.file_path).name
    if name in _SOURCE_CACHE:
        cached = _SOURCE_CACHE[name]
        return cached if cached and cached.exists() else None

    stem = re.sub(r"__(html|pdf)\.json$", "", name, flags=re.IGNORECASE)
    if not stem or "/" in stem or "\\" in stem or ".." in stem:
        return None

    root = Path(REPORT_DATA_ROOT)
    day = report.report_date.strftime("%Y%m%d") if report.report_date else None
    candidates = [stem + ext for ext in (".html", ".PDF", ".pdf", ".htm")]

    # 优先按研报日期目录精确命中，避免每次都扫全量目录
    if day:
        for candidate in candidates:
            direct = root / day / candidate
            if direct.is_file():
                _SOURCE_CACHE[name] = direct
                return direct

    # 少数文件所在日期目录与 report_date 不一致，再按文件名兜底查找
    for candidate in candidates:
        found = next(root.rglob(candidate), None)
        if found and found.is_file():
            _SOURCE_CACHE[name] = found
            return found

    _SOURCE_CACHE[name] = None
    return None


@router.get("/reports/{report_id}")
def report_detail(report_id: int, db: Session = Depends(get_db)):
    row = (
        db.query(Report, Institution)
        .join(Institution, Report.institution_id == Institution.id)
        .filter(Report.id == report_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="研报不存在")

    rep, inst = row
    opinions = db.query(Opinion).filter(Opinion.report_id == rep.id).all()

    return ok({
        "id": rep.id,
        "institution": inst.name,
        "reportDate": rep.report_date.isoformat(),
        "title": rep.title,
        "reportNo": rep.report_no,
        "sourceUrl": f"/api/v1/reports/{rep.id}/source" if rep.file_path else "",
        "parseStatus": rep.parse_status,
        "opinions": [
            {
                "variety": o.variety_code,
                "direction": o.direction,
                "horizon": o.horizon,
                "confidence": float(o.confidence) if o.confidence is not None else None,
                "reason": o.reason,
                "evidence": o.evidence,
            }
            for o in opinions
        ],
    })


@router.get("/reports/{report_id}/source")
def report_source(report_id: int, db: Session = Depends(get_db)):
    """打开标准化数据集中对应的原始 HTML / PDF 研报。"""
    rep = db.query(Report).filter(Report.id == report_id).first()
    if not rep:
        raise HTTPException(status_code=404, detail="研报不存在")

    path = _resolve_source(rep)
    if not path:
        raise HTTPException(status_code=404, detail="原始研报文件不存在")

    media_type = "application/pdf" if path.suffix.lower() == ".pdf" else "text/html"
    # Content-Disposition 头只能是 latin-1，中文文件名不要塞进去
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Content-Disposition": "inline"},
    )
