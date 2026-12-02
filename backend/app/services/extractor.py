"""观点抽取统一入口：规则优先，AI 兜底，再做校验。

流程：
1. rule_extractor 产出候选
2. 候选置信度 >= RULE_MIN_CONFIDENCE 则直接采用
3. 否则调用 ai_client（失败记入 failures，不静默丢弃）
4. schemas.opinion 校验字段、品种、方向、证据溯源、置信度
5. 输出 opinions + failures
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from ..schemas.opinion import (
    CONFIDENCE_THRESHOLD,
    VALID_VARIETY_CODES,
    ExtractFailure,
    OpinionOut,
    locate_source_page,
    normalize_opinion_dict,
    validate_evidence_in_pages,
    validate_evidence_in_text,
)
from . import ai_client, prompts, rule_extractor

logger = logging.getLogger(__name__)

# 规则结果达到该置信度则跳过 AI
RULE_MIN_CONFIDENCE = float(__import__("os").getenv("RULE_MIN_CONFIDENCE", "0.75"))

# 是否启用 AI 兜底（批量联调可关闭以节省配额）
ENABLE_AI_FALLBACK = __import__("os").getenv("ENABLE_AI_FALLBACK", "1") not in (
    "0", "false", "False", "no",
)


@dataclass
class ExtractResult:
    """单份研报抽取结果。"""

    opinions: list[OpinionOut] = field(default_factory=list)
    failures: list[ExtractFailure] = field(default_factory=list)
    used_ai: bool = False
    rule_hit: bool = False
    elapsed_ms: int = 0


def _failure(
    report: dict,
    stage: str,
    error_type: str,
    message: str,
    detail: Optional[str] = None,
) -> ExtractFailure:
    return ExtractFailure(
        file_hash=str(report.get("file_hash") or ""),
        filename=report.get("filename"),
        institution=report.get("institution"),
        report_date=report.get("report_date"),
        stage=stage,
        error_type=error_type,
        message=message[:500],
        detail=(detail or "")[:500] or None,
    )


def _build_meta(report: dict) -> dict[str, Any]:
    """组装观点公共元数据。"""

    return {
        "institution": report.get("institution") or "未知机构",
        "report_date": report.get("report_date") or "",
        "report_no": report.get("report_no"),
        "title": report.get("title"),
        # file_path 使用项目内可追溯相对路径，不依赖预处理绝对路径
        "file_path": report.get("relative_path") or report.get("filename"),
        "file_hash": report.get("file_hash") or "",
    }


def _candidate_to_opinion(
    cand: rule_extractor.RuleCandidate,
    report: dict,
    meta: dict,
) -> dict:
    raw = {
        **meta,
        "variety_code": cand.variety_code,
        "contract_code": cand.contract_code,
        "horizon": cand.horizon,
        "direction": cand.direction,
        "raw_direction": cand.raw_direction,
        "strategy": cand.strategy,
        "reason": cand.reason,
        "evidence": cand.evidence,
        "source_page": cand.source_page,
        "extraction_method": "RULE",
        "confidence": cand.confidence,
    }
    # 页码缺失时再定位一次
    if raw.get("source_page") is None:
        raw["source_page"] = locate_source_page(
            cand.evidence, report.get("pages") or []
        )
    return raw


def _validate_and_pack(
    raw: dict,
    report: dict,
    stage: str,
    failures: list[ExtractFailure],
) -> Optional[OpinionOut]:
    """校验并打包单条观点；失败写入 failures。"""

    data = normalize_opinion_dict(raw)
    text = report.get("cleaned_text") or ""

    # 证据溯源：正文 + 页级表格
    evidence = data.get("evidence") or ""
    text = report.get("cleaned_text") or ""
    pages = report.get("pages") or []
    if not (validate_evidence_in_text(evidence, text) or validate_evidence_in_pages(evidence, pages)):
        failures.append(
            _failure(
                report,
                stage=stage,
                error_type="EVIDENCE_MISMATCH",
                message="原文依据无法匹配",
                detail=evidence[:120],
            )
        )
        return None

    # 页码
    if data.get("source_page") is None:
        data["source_page"] = locate_source_page(
            evidence, report.get("pages") or []
        )

    try:
        opinion = OpinionOut(**data)
    except Exception as exc:  # pydantic ValidationError 等
        failures.append(
            _failure(
                report,
                stage=stage,
                error_type="SCHEMA_INVALID",
                message=str(exc)[:300],
            )
        )
        return None

    # 方向 UNKNOWN 仍保留，但单独记失败类型便于统计（不删除）
    if opinion.direction == "UNKNOWN":
        failures.append(
            _failure(
                report,
                stage=stage,
                error_type="DIRECTION_UNKNOWN",
                message="观点方向无法判断",
                detail=opinion.evidence[:120],
            )
        )
        # UNKNOWN 仍返回，由调用方决定是否入库（不计入指数）

    # 低置信度标记待复核
    opinion = opinion.apply_review_rule()
    if opinion.review_status == "pending":
        failures.append(
            _failure(
                report,
                stage=stage,
                error_type="LOW_CONFIDENCE",
                message=f"低置信度观点 confidence={opinion.confidence}",
                detail=opinion.evidence[:120],
            )
        )

    return opinion


def _run_rule(
    report: dict,
    variety_code: Optional[str],
) -> tuple[list[dict], bool]:
    """执行规则抽取，返回 (raw_list, rule_hit)。

    variety_code 为 None/"ALL" 时抽取正文全部品种。
    """

    target = None
    if variety_code and str(variety_code).upper() not in ("ALL", "*", ""):
        target = str(variety_code).upper()

    cands = rule_extractor.extract_from_report(report, variety_code=target)
    if not cands:
        return [], False
    meta = _build_meta(report)
    raws = [_candidate_to_opinion(c, report, meta) for c in cands]
    return raws, True


def _run_ai(report: dict, variety_code: Optional[str]) -> list[dict]:
    """AI 兜底抽取，返回 raw 列表；异常向上抛出由调用方记录。"""

    meta = _build_meta(report)
    target = "ALL"
    if variety_code and str(variety_code).upper() not in ("ALL", "*", ""):
        target = str(variety_code).upper()

    prompt = prompts.build_prompt(
        report.get("cleaned_text") or "",
        institution=meta.get("institution") or "",
        report_date=meta.get("report_date") or "",
        title=meta.get("title") or "",
        variety_code=target,
    )
    result = ai_client.chat_complete(prompt)
    payload = ai_client.extract_json_payload(result.content)
    items = payload.get("opinions")
    if items is None and isinstance(payload, dict) and "direction" in payload:
        items = [payload]
    if not isinstance(items, list):
        raise ai_client.AIJSONParseError("opinions 不是数组")

    raws = []
    for item in items:
        if not isinstance(item, dict):
            continue
        code = str(item.get("variety_code") or "").strip().upper()
        if not code:
            continue
        # 指定品种时过滤；ALL 时保留合法品种
        if target != "ALL" and code != target:
            continue
        if code not in VALID_VARIETY_CODES:
            continue
        raw = {**meta, **item, "variety_code": code, "extraction_method": "AI"}
        if raw.get("source_page") in (None, "", 0):
            raw["source_page"] = locate_source_page(
                str(item.get("evidence") or ""), report.get("pages") or []
            )
        raws.append(raw)
    return raws


def extract_report(
    report: dict,
    *,
    variety_code: Optional[str] = None,
    use_ai: Optional[bool] = None,
) -> ExtractResult:
    """对单份标准化研报执行完整抽取流程。

    variety_code:
      - None / "ALL"：全品种
      - 具体代码（如 "RB"）：仅该品种
    """

    import time

    started = time.perf_counter()
    result = ExtractResult()

    if not isinstance(report, dict):
        result.failures.append(
            ExtractFailure(
                file_hash="",
                stage="input",
                error_type="INVALID_REPORT",
                message="报告不是 dict",
            )
        )
        return result

    if not report.get("file_hash"):
        result.failures.append(
            _failure(report, "input", "MISSING_HASH", "缺少 file_hash")
        )
        return result

    text = report.get("cleaned_text") or ""
    if not text.strip():
        result.failures.append(
            _failure(report, "input", "EMPTY_TEXT", "正文为空")
        )
        return result

    target = None
    if variety_code and str(variety_code).upper() not in ("ALL", "*", ""):
        target = str(variety_code).upper()
        if not rule_extractor.contains_variety(text, target):
            return result
    else:
        # 全品种：正文至少要提到一个已知品种
        if not rule_extractor.contains_variety_any(text):
            return result

    # ---- 规则 ----
    try:
        rule_raws, rule_hit = _run_rule(report, target)
    except Exception as exc:
        rule_raws, rule_hit = [], False
        result.failures.append(
            _failure(report, "rule", "RULE_ERROR", str(exc))
        )

    result.rule_hit = rule_hit

    strong = [
        r for r in rule_raws
        if float(r.get("confidence") or 0) >= RULE_MIN_CONFIDENCE
        and str(r.get("direction") or "") != "UNKNOWN"
    ]

    use_ai_flag = ENABLE_AI_FALLBACK if use_ai is None else use_ai
    selected: list[dict] = []
    ai_error: Optional[str] = None

    if strong:
        selected = strong
    elif use_ai_flag:
        try:
            ai_raws = _run_ai(report, target)
            result.used_ai = True
            selected = ai_raws or rule_raws
        except ai_client.AIClientError as exc:
            ai_error = f"AI接口调用失败: {exc}"
        except ai_client.AIJSONParseError as exc:
            ai_error = f"JSON解析失败: {exc}"
        except Exception as exc:
            ai_error = f"AI兜底异常: {exc}"

        if ai_error:
            result.failures.append(
                _failure(report, "ai", "AI_ERROR", ai_error)
            )
            selected = rule_raws
    else:
        selected = rule_raws

    # ---- 校验打包 ----
    for raw in selected:
        stage = "ai" if raw.get("extraction_method") == "AI" else "rule"
        opinion = _validate_and_pack(raw, report, stage, result.failures)
        if opinion is not None:
            result.opinions.append(opinion)

    result.elapsed_ms = int((time.perf_counter() - started) * 1000)
    return result
