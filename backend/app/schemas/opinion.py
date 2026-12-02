"""观点输出结构与校验规则。

统一契约（docs/11_后端分工与契约.md）：
- direction ∈ {BULL, BEAR, NEUTRAL, UNKNOWN}
- horizon ∈ {intraday, short, medium}
- confidence ∈ [0, 1]；低于 0.6 入库时标记待复核
- evidence 必须能在原文中定位，否则视为溯源失败
"""
from __future__ import annotations

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Direction = Literal["BULL", "BEAR", "NEUTRAL", "UNKNOWN"]
Horizon = Literal["intraday", "short", "medium"]
Method = Literal["RULE", "AI"]
ReviewStatus = Literal["auto", "pending", "manual"]

# 置信度阈值：低于该值仍可入库，但 review_status=pending
CONFIDENCE_THRESHOLD = 0.6

# 方向枚举与合法值
VALID_DIRECTIONS = ("BULL", "BEAR", "NEUTRAL", "UNKNOWN")
VALID_HORIZONS = ("intraday", "short", "medium")
VALID_METHODS = ("RULE", "AI")

# 品种白名单：与 services/variety_dict 共用，覆盖全市场常见品种
try:
    from ..services.variety_dict import VALID_VARIETY_CODES
except Exception:  # pragma: no cover - 独立导入场景
    VALID_VARIETY_CODES = frozenset(
        {
            "RB", "HC", "I", "J", "JM", "FG", "SA",
            "CU", "AL", "ZN", "PB", "NI", "SN", "SS", "AU", "AG",
            "SC", "FU", "BU", "RU", "NR", "EG", "PTA", "MA", "TA",
            "PP", "L", "V", "UR", "PF",
            "M", "Y", "P", "C", "CS", "JD", "LH", "A", "B", "RM", "OI",
            "SR", "CF", "AP",
            "IF", "IH", "IC", "IM", "T", "TF",
        }
    )


class OpinionOut(BaseModel):
    """单条结构化观点（入库/落盘统一结构）。"""

    institution: str = Field(..., min_length=1, max_length=64)
    report_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    report_no: Optional[str] = Field(default=None, max_length=64)
    title: Optional[str] = Field(default=None, max_length=255)
    file_path: Optional[str] = Field(default=None, max_length=512)
    file_hash: str = Field(..., min_length=8, max_length=64)
    variety_code: str = Field(..., min_length=1, max_length=16)
    contract_code: Optional[str] = Field(default=None, max_length=16)
    horizon: Horizon = "short"
    direction: Direction
    raw_direction: Optional[str] = Field(default=None, max_length=64)
    strategy: Optional[str] = Field(default=None, max_length=128)
    reason: Optional[str] = Field(default=None, max_length=512)
    evidence: str = Field(..., min_length=1, max_length=1024)
    source_page: Optional[int] = Field(default=None, ge=1)
    extraction_method: Method
    confidence: float = Field(..., ge=0.0, le=1.0)
    review_status: ReviewStatus = "auto"

    @field_validator("variety_code")
    @classmethod
    def _check_variety(cls, v: str) -> str:
        code = v.strip().upper()
        if code not in VALID_VARIETY_CODES:
            raise ValueError(f"不支持的品种代码: {code}")
        return code

    @field_validator("contract_code")
    @classmethod
    def _check_contract(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        code = str(v).strip().upper()
        if not re.fullmatch(r"[A-Z]{1,3}\d{3,4}", code):
            raise ValueError(f"非法合约代码: {code}")
        return code

    @field_validator("confidence")
    @classmethod
    def _clamp_confidence(cls, v: float) -> float:
        return round(min(1.0, max(0.0, float(v))), 2)

    @field_validator("evidence")
    @classmethod
    def _strip_evidence(cls, v: str) -> str:
        text = re.sub(r"\s+", " ", str(v)).strip()
        if not text:
            raise ValueError("evidence 不能为空")
        return text[:1024]

    def apply_review_rule(self) -> "OpinionOut":
        """置信度低于阈值时标记待复核，不删除记录。"""
        if self.confidence < CONFIDENCE_THRESHOLD:
            return self.model_copy(update={"review_status": "pending"})
        return self


class ExtractFailure(BaseModel):
    """抽取失败/异常记录，便于批量任务落盘追溯。"""

    file_hash: str
    filename: Optional[str] = None
    institution: Optional[str] = None
    report_date: Optional[str] = None
    stage: str
    error_type: str
    message: str
    detail: Optional[str] = None


def validate_evidence_in_text(evidence: str, source_text: str) -> bool:
    """校验 evidence 是否能在原文中定位（忽略空白差异）。"""

    if not evidence or not source_text:
        return False

    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", s)

    ev = _norm(evidence)
    src = _norm(source_text)
    if not ev:
        return False
    if ev in src:
        return True
    # 允许截断证据：取前 20 字再匹配
    head = ev[:20]
    return bool(head) and head in src


def validate_evidence_in_pages(evidence: str, pages: list) -> bool:
    """在页级正文或结构化表格中定位证据。"""

    if not evidence or not pages:
        return False
    if validate_evidence_in_text(evidence, ""):
        return False

    for page in pages:
        if not isinstance(page, dict) or page.get("excluded"):
            continue
        for key in ("cleaned_text", "text", "raw_text"):
            val = page.get(key)
            if isinstance(val, str) and validate_evidence_in_text(evidence, val):
                return True
        tables = page.get("tables") or []
        if not isinstance(tables, list):
            continue
        for table in tables:
            if not isinstance(table, list):
                continue
            for row in table:
                if not isinstance(row, list):
                    continue
                row_text = " ".join(str(c) for c in row if c is not None)
                if validate_evidence_in_text(evidence, row_text):
                    return True
                # 表格单元格拼接与 cleaned_text 排版可能不一致：按关键词头匹配
                head = re.sub(r"\s+", "", evidence)[:12]
                if head and head in re.sub(r"\s+", "", row_text):
                    return True
    return False


def locate_source_page(evidence: str, pages: list[dict]) -> Optional[int]:
    """在页级正文或表格中定位证据页码；无法确认时返回 None。"""

    if not evidence or not pages:
        return None

    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", s or "")

    target = _norm(evidence)
    head = target[:16]
    if not head:
        return None

    for page in pages:
        if not isinstance(page, dict) or page.get("excluded"):
            continue
        chunks = []
        for key in ("cleaned_text", "text", "raw_text"):
            val = page.get(key)
            if isinstance(val, str):
                chunks.append(val)
        tables = page.get("tables") or []
        if isinstance(tables, list):
            for table in tables:
                if not isinstance(table, list):
                    continue
                for row in table:
                    if isinstance(row, list):
                        chunks.append(" ".join(str(c) for c in row if c is not None))
        blob = _norm("".join(chunks))
        if head and head in blob:
            num = page.get("page_number")
            try:
                return int(num) if num is not None else None
            except (TypeError, ValueError):
                return None
    return None


def normalize_opinion_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """把规则/AI 原始字段归一为 OpinionOut 可接受的字典。"""

    data = dict(raw or {})
    # 枚举归一
    direction = str(data.get("direction") or "UNKNOWN").strip().upper()
    if direction not in VALID_DIRECTIONS:
        direction = "UNKNOWN"
    data["direction"] = direction

    horizon = str(data.get("horizon") or "short").strip().lower()
    if horizon not in VALID_HORIZONS:
        horizon = "short"
    data["horizon"] = horizon

    method = str(data.get("extraction_method") or "AI").strip().upper()
    if method not in VALID_METHODS:
        method = "AI"
    data["extraction_method"] = method

    # 置信度
    try:
        conf = float(data.get("confidence"))
    except (TypeError, ValueError):
        conf = 0.5
    data["confidence"] = round(min(1.0, max(0.0, conf)), 2)

    # 可选空串转 None
    for key in ("report_no", "title", "file_path", "contract_code",
                "raw_direction", "strategy", "reason"):
        if key in data and data[key] is not None:
            val = str(data[key]).strip()
            data[key] = val or None

    # source_page
    sp = data.get("source_page")
    if sp is None or sp == "":
        data["source_page"] = None
    else:
        try:
            data["source_page"] = int(sp)
        except (TypeError, ValueError):
            data["source_page"] = None

    return data
