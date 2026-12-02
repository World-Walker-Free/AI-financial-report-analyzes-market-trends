"""Prompt 构建：观点抽取 few-shot 模板。

模板文件位于 backend/prompts/opinion_extraction.txt；
此处负责占位符替换与正文截断。
"""
from __future__ import annotations

from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"
DEFAULT_TEMPLATE = PROMPT_DIR / "opinion_extraction.txt"

# 单次请求正文上限，控制 token 与超时
MAX_TEXT_CHARS = int(__import__("os").getenv("PROMPT_MAX_CHARS", "6000"))

SYSTEM_RULES = """你是期货研报观点抽取助手。只输出一个 JSON 对象，不要输出其他文字。
JSON 字段：
{
  "opinions": [
    {
      "variety_code": "品种代码，如 RB/CU/I/M",
      "contract_code": "合约如 RB2405 或 null",
      "horizon": "intraday|short|medium",
      "direction": "BULL|BEAR|NEUTRAL|UNKNOWN",
      "raw_direction": "研报原始表述",
      "strategy": "操作建议，可 null",
      "reason": "理由摘要，可 null",
      "evidence": "原文依据，必须逐字来自研报",
      "source_page": 页码或 null,
      "confidence": 0.0 到 1.0
    }
  ]
}
规则：
1. 抽取正文中出现的全部期货品种观点（黑色/有色/能化/农产品/金融均可能）。
2. 若指定了目标品种，只输出该品种；未指定则输出全部有明确观点的品种。
3. 区分历史行情与未来预期：昨日下跌不能判为 BEAR。
4. evidence 必须是原文片段，禁止改写或编造。
5. 无法判断方向时 direction=UNKNOWN，confidence<=0.4。
6. 一份研报可输出 0 条或多条；不同品种分开输出。
"""


def _load_template(path: Path | None = None) -> str:
    p = path or DEFAULT_TEMPLATE
    if p.is_file():
        return p.read_text(encoding="utf-8")
    return "{{TEXT}}"


def truncate_text(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    """截断正文，优先保留开头（标题与核心观点常在前部）。"""

    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[正文截断]..."


def build_prompt(
    report_text: str,
    *,
    institution: str = "",
    report_date: str = "",
    title: str = "",
    variety_code: str = "ALL",
) -> str:
    """组装完整 prompt；variety_code=ALL 表示全品种。"""

    template = _load_template()
    body = truncate_text(report_text)
    target = variety_code or "ALL"
    if str(target).upper() in ("ALL", "*", "", "NONE"):
        target_label = "全部品种"
    else:
        target_label = str(target).upper()

    prompt = template.replace("{{SYSTEM_RULES}}", SYSTEM_RULES)
    prompt = prompt.replace("{{INSTITUTION}}", institution or "未知机构")
    prompt = prompt.replace("{{REPORT_DATE}}", report_date or "")
    prompt = prompt.replace("{{TITLE}}", title or "")
    prompt = prompt.replace("{{VARIETY_CODE}}", target_label)
    prompt = prompt.replace("{{TEXT}}", body)
    return prompt
