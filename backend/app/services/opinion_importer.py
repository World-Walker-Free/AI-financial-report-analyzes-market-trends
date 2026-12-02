"""观点导入：把 A（观点抽取）的输出写进 t_report / t_view。

不依赖原始研报：只要每条观点带机构、日期，就能生成一条"轻量报告记录"，
报告与观点一对多；重复导入按 file_hash 幂等。

支持的输入形态（JSON）：
1) 报告列表：
   [{"institution":"宝城期货","report_date":"2024-03-29","report_no":"210703",
     "title":"螺纹钢日报","opinions":[{...}]}, ...]
2) 单条报告对象：{"institution":..., "opinions":[...]}
3) 包一层：{"reports":[...]}

观点字段见 docs/12_观点交付格式.md。
"""
import hashlib
from typing import Iterable

from sqlalchemy.orm import Session

from ..models import Report
from ..repositories.import_service import import_report


def derive_file_hash(institution: str, report_date: str, report_no: str = None, title: str = None) -> str:
    """没有原始文件哈希时，用稳定业务键生成（保证重复导入幂等）。"""
    seed = "|".join([
        (institution or "").strip(),
        str(report_date or "").strip(),
        (report_no or "").strip(),
        (title or "").strip(),
    ])
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def normalize_payload(payload) -> list:
    """把各种输入形态统一成报告记录列表。"""
    if isinstance(payload, dict):
        if "reports" in payload:
            return list(payload["reports"])
        return [payload]
    if isinstance(payload, list):
        return list(payload)
    raise ValueError("观点 JSON 必须是对象或数组")


def build_report_meta(record: dict) -> dict:
    institution = (record.get("institution") or "").strip()
    report_date = record.get("report_date") or record.get("date")
    report_no = record.get("report_no") or record.get("report_id")
    title = record.get("title")

    if not institution or not report_date:
        raise ValueError("观点记录缺少 institution 或 report_date")

    file_hash = (record.get("file_hash") or "").strip() or derive_file_hash(
        institution, report_date, report_no, title
    )
    return {
        "institution": institution,
        "report_date": report_date,
        "report_no": report_no,
        "title": title,
        "file_path": record.get("file_path") or record.get("source_path"),
        "file_hash": file_hash,
    }


def extract_opinions(record: dict) -> list:
    opinions = record.get("opinions") or record.get("views") or []
    # 允许记录本身就是一条观点
    if not opinions and record.get("variety_code"):
        opinions = [record]
    return opinions


def import_payload(db: Session, payload) -> dict:
    """导入一个观点 JSON，返回统计。单条失败不中断。"""
    stats = {"reports": 0, "opinions": 0, "duplicates": 0, "failed": 0}
    errors = []

    for index, record in enumerate(normalize_payload(payload)):
        try:
            meta = build_report_meta(record)
            opinions = extract_opinions(record)
            before = db.query(Report).filter(Report.file_hash == meta["file_hash"]).first()
            n = import_report(db, meta, opinions)
            stats["opinions"] += n
            if before:
                stats["duplicates"] += 1
            stats["reports"] += 1
        except Exception as exc:  # 单条失败不中断
            stats["failed"] += 1
            errors.append(f"#{index}: {exc}")

    stats["errors"] = errors[:20]
    return stats
