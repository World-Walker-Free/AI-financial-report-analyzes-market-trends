"""观点抽取单测：全品种规则、校验、AI JSON 解析。

运行：python -m pytest tests/test_extract.py -q
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.schemas.opinion import (  # noqa: E402
    OpinionOut,
    locate_source_page,
    normalize_opinion_dict,
    validate_evidence_in_text,
)
from app.services import ai_client  # noqa: E402
from app.services.rule_extractor import (  # noqa: E402
    contains_variety,
    detect_varieties,
    extract_contract,
    extract_from_text,
)
from app.services.extractor import extract_report  # noqa: E402


SAMPLE_TEXT = """
螺纹钢：下游需求恢复不及预期，短期钢价震荡偏弱运行。
操作建议：逢高做空，注意仓位。
铜：伦铜库存偏低，预计沪铜偏强震荡，逢低做多。
铁矿石短期或承压，建议观望。
昨日螺纹钢下跌2%，成交一般。
"""

REPORT = {
    "filename": "test__pdf.json",
    "file_hash": "a" * 64,
    "institution": "测试期货",
    "report_date": "2024-03-29",
    "title": "多品种日报",
    "cleaned_text": SAMPLE_TEXT,
    "pages": [
        {
            "page_number": 1,
            "excluded": False,
            "cleaned_text": SAMPLE_TEXT,
        }
    ],
    "processing_status": "SUCCESS",
}


def test_contains_variety():
    assert contains_variety("螺纹钢偏弱", "RB")
    assert contains_variety("RB2405 合约", "RB")
    assert contains_variety("沪铜偏强", "CU")
    assert contains_variety("铁矿石", "I")
    assert not contains_variety("铁矿石偏弱", "RB")
    # 短英文代码不裸词匹配
    assert not contains_variety("I am fine", "I")


def test_detect_varieties():
    codes = detect_varieties(SAMPLE_TEXT)
    assert "RB" in codes
    assert "CU" in codes
    assert "I" in codes


def test_extract_contract():
    assert extract_contract("关注 RB2405 走势") == "RB2405"
    assert extract_contract("螺纹钢震荡") is None
    assert extract_contract("CU2405 偏强", "CU") == "CU2405"


def test_rule_extract_multi_variety():
    cands = extract_from_text(SAMPLE_TEXT, pages=REPORT["pages"], variety_code=None)
    assert cands, "全品种应至少抽出一条候选"
    codes = {c.variety_code for c in cands}
    assert "RB" in codes
    rb = next(c for c in cands if c.variety_code == "RB")
    assert rb.direction in ("BEAR", "NEUTRAL")
    assert rb.source_page == 1


def test_rule_extract_single_variety():
    cands = extract_from_text(SAMPLE_TEXT, variety_code="CU")
    assert all(c.variety_code == "CU" for c in cands)
    assert cands
    assert cands[0].direction in ("BULL", "NEUTRAL")


def test_historical_not_bull_bear_alone():
    text = "昨日螺纹钢期货收盘下跌1.5%，报3480元/吨。"
    cands = extract_from_text(text, variety_code="RB")
    assert all(c.confidence < 0.6 for c in cands) or not cands


def test_opinion_schema_and_review():
    raw = normalize_opinion_dict(
        {
            "institution": "测试期货",
            "report_date": "2024-03-29",
            "file_hash": "b" * 64,
            "variety_code": "rb",
            "direction": "bear",
            "horizon": "SHORT",
            "evidence": "操作建议：逢高做空",
            "extraction_method": "RULE",
            "confidence": 0.5,
        }
    )
    op = OpinionOut(**raw)
    assert op.variety_code == "RB"
    assert op.direction == "BEAR"
    assert op.horizon == "short"
    op2 = op.apply_review_rule()
    assert op2.review_status == "pending"


def test_multi_variety_schema_accepted():
    for code in ("RB", "CU", "I", "M", "SA"):
        raw = normalize_opinion_dict(
            {
                "institution": "x",
                "report_date": "2024-03-29",
                "file_hash": "d" * 64,
                "variety_code": code,
                "direction": "BULL",
                "evidence": "偏多运行",
                "confidence": 0.8,
            }
        )
        op = OpinionOut(**raw)
        assert op.variety_code == code


def test_unknown_variety_rejected():
    raw = normalize_opinion_dict(
        {
            "institution": "x",
            "report_date": "2024-03-29",
            "file_hash": "c" * 64,
            "variety_code": "XX",
            "direction": "BULL",
            "evidence": "偏多",
            "confidence": 0.8,
        }
    )
    try:
        OpinionOut(**raw)
        raised = False
    except Exception:
        raised = True
    assert raised


def test_evidence_validate_and_page():
    assert validate_evidence_in_text("逢高做空", SAMPLE_TEXT)
    assert not validate_evidence_in_text("完全不存在的句子xyz", SAMPLE_TEXT)
    page = locate_source_page("逢高做空", REPORT["pages"])
    assert page == 1


def test_extract_json_payload():
    text = '前置说明 {"opinions":[]} 后置'
    data = ai_client.extract_json_payload(text)
    assert data == {"opinions": []}

    fenced = '```json\n{"opinions":[{"direction":"BEAR"}]}\n```'
    data2 = ai_client.extract_json_payload(fenced)
    assert data2["opinions"][0]["direction"] == "BEAR"


def test_extract_report_all_varieties():
    result = extract_report(REPORT, variety_code=None, use_ai=False)
    assert result.opinions, "全品种规则路径应产出观点"
    assert result.opinions[0].extraction_method == "RULE"
    assert result.opinions[0].file_hash == "a" * 64
    assert result.opinions[0].institution == "测试期货"
    codes = {o.variety_code for o in result.opinions}
    assert "RB" in codes


def test_extract_report_single_variety():
    result = extract_report(REPORT, variety_code="RB", use_ai=False)
    assert result.opinions
    assert all(o.variety_code == "RB" for o in result.opinions)