"""规则抽取：词典 + 正则 + 置信度打分（全品种）。

职责边界：
- 从 cleaned_text / pages 中识别多品种明确观点
- 不调用 AI、不写数据库
- variety_code 传具体代码时只抽该品种；传 None/"ALL" 时抽取正文全部品种

历史行情（昨日/上周下跌）不作为看空依据；需出现预期/策略类表述。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, List, Optional, Sequence, Union

from .variety_dict import (
    ANY_CONTRACT_PATTERN,
    CONTRACT_PATTERNS,
    VARIETY_ALIASES,
    contains_variety,
    detect_varieties,
    extract_contract as _extract_contract_by_code,
    nearest_variety,
    preceding_variety,
)

# 方向词典
BULL_WORDS = (
    "看多", "偏多", "做多", "逢低做多", "低吸", "多头", "上涨预期",
    "震荡偏强", "偏强运行", "企稳回升", "反弹做多", "建议做多",
    "多单持有", "谨慎偏多", "短线偏多", "中期看涨",
)
BEAR_WORDS = (
    "看空", "偏空", "做空", "逢高做空", "高空", "空头", "下跌预期",
    "震荡偏弱", "偏弱运行", "承压下行", "反弹偏空", "建议做空",
    "空单持有", "谨慎偏空", "短线偏空", "中期看跌",
)
NEUTRAL_WORDS = (
    "震荡", "区间震荡", "多空交织", "观望", "高抛低吸",
    "宽幅震荡", "窄幅整理", "方向不明",
)

STRATEGY_PATTERNS = (
    (re.compile(r"(逢低做多|低吸做多|建议做多|反弹做多)"), "BULL", 0.92),
    (re.compile(r"(逢高做空|高空做空|建议做空|反弹偏空|高点做空)"), "BEAR", 0.92),
    (re.compile(r"(多单持有|多单继续持有|持有多单)"), "BULL", 0.90),
    (re.compile(r"(空单持有|空单继续持有|持有空单)"), "BEAR", 0.90),
    (re.compile(r"(偏空运行|偏弱运行|震荡偏弱|承压运行)"), "BEAR", 0.82),
    (re.compile(r"(偏多运行|偏强运行|震荡偏强|企稳走强)"), "BULL", 0.82),
    (re.compile(r"(区间震荡|高抛低吸|暂时观望|建议观望)"), "NEUTRAL", 0.78),
)

FUTURE_CUE = re.compile(
    r"(预计|预期|认为|建议|策略|操作|后市|展望|或将|有望|倾向|"
    r"观点|判断|维持.*思路|关注.*机会)",
)

HISTORICAL_CUE = re.compile(
    r"(昨日|上周|上一交易日|前日|当日收盘|今日开盘|盘中一度|"
    r"隔夜|本周一|本周二|本周三|本周四|本周五)",
)

HORIZON_RULES = (
    (re.compile(r"(日内|盘中|短线|超短线|日内交易)"), "intraday"),
    (re.compile(r"(短期|本周|下周|近月|一周以内)"), "short"),
    (re.compile(r"(中期|中长期|两个月|一季|下月|月度)"), "medium"),
)

STRATEGY_SENTENCE = re.compile(
    r"(操作建议|交易建议|策略建议|操作上|策略上|投资建议)"
    r"[:：]?\s*([^\n。；;]{2,80})",
)

WINDOW_BEFORE = 12
WINDOW_AFTER = 18

# 默认最多每品种保留条数
MAX_PER_VARIETY = 2
MAX_TOTAL_DEFAULT = 12


@dataclass
class RuleCandidate:
    """规则抽取候选结果。"""

    variety_code: str
    direction: str
    confidence: float
    evidence: str
    raw_direction: Optional[str] = None
    strategy: Optional[str] = None
    reason: Optional[str] = None
    contract_code: Optional[str] = None
    horizon: str = "short"
    source_page: Optional[int] = None
    score_detail: dict[str, Any] = field(default_factory=dict)


def _normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("　", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def contains_variety_any(text: str) -> bool:
    """正文是否提及任一已知品种。"""

    if not text:
        return False
    if ANY_CONTRACT_PATTERN.search(text):
        return True
    return bool(detect_varieties(text))


def extract_contract(text: str, variety_code: Optional[str] = None) -> Optional[str]:
    return _extract_contract_by_code(text, variety_code)


def _score_direction_window(window: str, full_text: str, start: int) -> tuple[str, float, str]:
    for pattern, direction, conf in STRATEGY_PATTERNS:
        m = pattern.search(window)
        if m:
            return direction, conf, m.group(0)

    bull_hit = next((w for w in BULL_WORDS if w in window), None)
    bear_hit = next((w for w in BEAR_WORDS if w in window), None)
    neutral_hit = next((w for w in NEUTRAL_WORDS if w in window), None)

    hits = []
    if bull_hit:
        hits.append(("BULL", bull_hit))
    if bear_hit:
        hits.append(("BEAR", bear_hit))
    if neutral_hit and not bull_hit and not bear_hit:
        hits.append(("NEUTRAL", neutral_hit))

    if not hits:
        return "UNKNOWN", 0.0, window[:WINDOW_AFTER]
    if len(hits) > 1:
        return "UNKNOWN", 0.35, window[:WINDOW_AFTER]

    direction, word = hits[0]
    base = {"BULL": 0.75, "BEAR": 0.75, "NEUTRAL": 0.70}[direction]

    if FUTURE_CUE.search(window) or FUTURE_CUE.search(
        full_text[max(0, start - 40): start + 80]
    ):
        base += 0.10
    if HISTORICAL_CUE.search(window):
        if not FUTURE_CUE.search(window):
            return "UNKNOWN", 0.2, word
        base -= 0.15

    return direction, min(0.95, max(0.4, base)), word


def _extract_horizon(text: str, default: str = "short") -> str:
    for pattern, horizon in HORIZON_RULES:
        if pattern.search(text):
            return horizon
    return default


def _find_page_for_evidence(evidence: str, pages: list[dict]) -> Optional[int]:
    if not evidence or not pages:
        return None

    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", s or "")

    head = _norm(evidence)[:16]
    if not head:
        return None

    for page in pages:
        if not isinstance(page, dict) or page.get("excluded"):
            continue
        parts = []
        for key in ("cleaned_text", "text", "raw_text"):
            val = page.get(key)
            if isinstance(val, str):
                parts.append(val)
        tables = page.get("tables") or []
        if isinstance(tables, list):
            for table in tables:
                if isinstance(table, list):
                    for row in table:
                        if isinstance(row, list):
                            parts.append(" ".join(str(c) for c in row if c is not None))
        if head in _norm("".join(parts)):
            try:
                num = page.get("page_number")
                return int(num) if num is not None else None
            except (TypeError, ValueError):
                return None
    return None


def _resolve_targets(
    text: str,
    variety_code: Optional[str],
) -> List[str]:
    """确定本次抽取的目标品种列表。"""

    if variety_code and str(variety_code).upper() not in ("ALL", "*", ""):
        code = str(variety_code).upper()
        return [code] if contains_variety(text, code) else []
    return detect_varieties(text)


def _context_has_variety(context: str, code: str, center: int = 0) -> bool:
    if contains_variety(context, code):
        return True
    # 多品种段落：用最近归属
    return nearest_variety(context, center, default="") == code


def extract_from_text(
    text: str,
    pages: Optional[list[dict]] = None,
    variety_code: Optional[str] = None,
    max_opinions: int = MAX_TOTAL_DEFAULT,
) -> list[RuleCandidate]:
    """对正文执行规则抽取。

    variety_code:
      - None / "ALL"：抽取正文出现的全部品种
      - 具体代码：只抽该品种
    """

    text = _normalize_text(text or "")
    pages = pages or []
    if not text:
        return []

    targets = _resolve_targets(text, variety_code)
    if not targets:
        return []

    candidates: list[RuleCandidate] = []
    seen_keys: set[tuple[str, str]] = set()  # (variety, evidence_head)

    def _push(cand: RuleCandidate) -> None:
        key = (cand.variety_code, cand.evidence[:40])
        if key in seen_keys:
            return
        # 同品种同方向保留更高置信
        for i, old in enumerate(candidates):
            if old.variety_code == cand.variety_code and old.direction == cand.direction:
                if cand.confidence > old.confidence:
                    candidates[i] = cand
                return
        seen_keys.add(key)
        candidates.append(cand)

    def _pick_variety(
        context: str,
        context_start: int,
        abs_pos: int,
        fixed: Optional[str],
    ) -> Optional[str]:
        """归属品种：context 内 abs_pos 之前的最近分节品种。"""

        if not context:
            return None
        local_pos = abs_pos - context_start
        local_pos = max(0, min(local_pos, len(context)))

        nearest = preceding_variety(context, local_pos, default="")
        if not nearest:
            nearest = nearest_variety(context, local_pos, default="")

        if fixed and str(fixed).upper() not in ("ALL", "*", ""):
            code = str(fixed).upper()
            if nearest == code:
                return code
            if not nearest and contains_variety(context, code):
                return code
            return None
        return nearest or None

    # 1) 操作建议句式
    for m in STRATEGY_SENTENCE.finditer(text):
        ctx_start = max(0, m.start() - 160)
        context = text[ctx_start: m.end() + 80]
        direction, conf, raw = _score_direction_window(
            m.group(0) + " " + m.group(2), context, m.start()
        )
        if direction == "UNKNOWN" or conf < 0.55:
            continue
        code = _pick_variety(context, ctx_start, m.start(), variety_code)
        if not code:
            continue
        evidence = _normalize_text(context)[:200]
        _push(
            RuleCandidate(
                variety_code=code,
                direction=direction,
                confidence=round(conf, 2),
                evidence=evidence,
                raw_direction=raw,
                strategy=_normalize_text(m.group(2))[:128] or None,
                contract_code=extract_contract(context, code),
                horizon=_extract_horizon(context),
                source_page=_find_page_for_evidence(evidence, pages),
                score_detail={"source": "strategy_sentence", "conf": conf},
            )
        )

    # 2) 方向词窗口
    words = sorted(set(BULL_WORDS + BEAR_WORDS + NEUTRAL_WORDS), key=len, reverse=True)
    for word in words:
        for m in re.finditer(re.escape(word), text):
            window = text[max(0, m.start() - WINDOW_BEFORE): m.end() + WINDOW_AFTER]
            ctx_start = max(0, m.start() - 200)
            context = text[ctx_start: m.end() + 160]
            direction, conf, raw = _score_direction_window(window, text, m.start())
            if direction == "UNKNOWN" or conf < 0.60:
                continue
            code = _pick_variety(context, ctx_start, m.start(), variety_code)
            if not code:
                continue
            evidence = _normalize_text(context)[:200]
            _push(
                RuleCandidate(
                    variety_code=code,
                    direction=direction,
                    confidence=round(conf, 2),
                    evidence=evidence,
                    raw_direction=raw,
                    contract_code=extract_contract(context, code),
                    horizon=_extract_horizon(context),
                    source_page=_find_page_for_evidence(evidence, pages),
                    score_detail={
                        "source": "lexicon_window",
                        "word": word,
                        "conf": conf,
                    },
                )
            )

    # 3) 表格：须含预期/策略，避免纯行情数据
    for page in pages:
        if not isinstance(page, dict) or page.get("excluded"):
            continue
        tables = page.get("tables") or []
        if not isinstance(tables, list):
            continue
        for table in tables:
            if not isinstance(table, list):
                continue
            for row in table:
                if not isinstance(row, list):
                    continue
                row_text = " ".join(str(c).strip() for c in row if c is not None)
                if not (
                    FUTURE_CUE.search(row_text)
                    or any(p.search(row_text) for p, _, _ in STRATEGY_PATTERNS)
                ):
                    continue
                direction, conf, raw = _score_direction_window(row_text, row_text, 0)
                if direction == "UNKNOWN" or conf < 0.70:
                    continue
                code = _pick_variety(row_text, 0, 0, variety_code)
                if not code:
                    continue
                evidence = _normalize_text(row_text)[:200]
                try:
                    page_num = page.get("page_number")
                    source_page = int(page_num) if page_num is not None else None
                except (TypeError, ValueError):
                    source_page = None
                _push(
                    RuleCandidate(
                        variety_code=code,
                        direction=direction,
                        confidence=round(min(0.93, conf + 0.05), 2),
                        evidence=evidence,
                        raw_direction=raw,
                        contract_code=extract_contract(row_text, code),
                        horizon=_extract_horizon(row_text),
                        source_page=source_page,
                        score_detail={"source": "table_cell", "conf": conf},
                    )
                )

    # 排序：置信度降序，再按品种
    candidates.sort(key=lambda c: (-c.confidence, c.variety_code, c.evidence))

    # 每品种最多 MAX_PER_VARIETY 条，总数上限 max_opinions
    per_count: dict[str, int] = {}
    picked: list[RuleCandidate] = []
    for cand in candidates:
        n = per_count.get(cand.variety_code, 0)
        if n >= MAX_PER_VARIETY:
            continue
        per_count[cand.variety_code] = n + 1
        picked.append(cand)
        if len(picked) >= max_opinions:
            break
    return picked


def extract_from_report(
    report: dict,
    variety_code: Optional[str] = None,
) -> list[RuleCandidate]:
    """从标准化研报 JSON 执行规则抽取；variety_code=None 表示全品种。"""

    if not isinstance(report, dict):
        return []

    text = report.get("cleaned_text") or ""
    pages = report.get("pages") or []
    if not isinstance(pages, list):
        pages = []

    return extract_from_text(
        text=text,
        pages=pages,
        variety_code=variety_code,
    )


# 兼容 re-export
__all__ = [
    "RuleCandidate",
    "contains_variety",
    "contains_variety_any",
    "detect_varieties",
    "extract_contract",
    "extract_from_report",
    "extract_from_text",
    "VARIETY_ALIASES",
]
