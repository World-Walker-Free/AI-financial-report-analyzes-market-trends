"""入库函数测试：对应联调说明第 8 节的 8 个场景。"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base  # noqa: E402
from app.models import Institution, Opinion, Report, Variety  # noqa: E402
from app.repositories.import_service import import_report  # noqa: E402

META = {
    "institution": "宝城期货",
    "report_date": "2024-03-29",
    "report_no": "210703",
    "title": "螺纹钢日报",
    "file_path": "data1/20240329/宝城期货_210703.pdf",
    "file_hash": "hash-001",
}

OPINIONS = [
    {
        "variety_code": "RB", "horizon": "short", "direction": "BEAR",
        "raw_direction": "震荡偏弱", "strategy": "逢高做空",
        "reason": "库存累积", "evidence": "预计短期承压",
        "confidence": 0.8, "extraction_method": "AI",
    },
    {
        "variety_code": "CU", "horizon": "intraday", "direction": "BULL",
        "reason": "伦铜反弹", "evidence": "日内偏强",
        "confidence": 0.7, "extraction_method": "RULE",
    },
]


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([Variety(code="RB", name="螺纹钢"), Variety(code="CU", name="沪铜")])
    session.commit()
    yield session
    session.close()


def test_first_import(db):
    assert import_report(db, META, OPINIONS) == 2
    assert db.query(Report).count() == 1
    assert db.query(Opinion).count() == 2
    assert db.query(Institution).count() == 1


def test_duplicate_import_skipped(db):
    import_report(db, META, OPINIONS)
    assert import_report(db, META, OPINIONS) == 0
    assert db.query(Report).count() == 1
    assert db.query(Opinion).count() == 2


def test_existing_report_gets_new_opinion(db):
    import_report(db, META, OPINIONS[:1])
    extra = dict(OPINIONS[1])
    assert import_report(db, META, [OPINIONS[0], extra]) == 1
    assert db.query(Report).count() == 1
    assert db.query(Opinion).count() == 2


def test_multi_opinions_one_report(db):
    many = OPINIONS + [dict(OPINIONS[0], horizon="medium")]
    assert import_report(db, META, many) == 3
    assert db.query(Report).count() == 1
    assert db.query(Opinion).count() == 3


def test_low_confidence_marked_pending(db):
    low = dict(OPINIONS[0], confidence=0.4)
    assert import_report(db, META, [low, OPINIONS[1]]) == 2
    pending = db.query(Opinion).filter(Opinion.review_status == "pending").one()
    assert pending.variety_code == "RB"
    assert float(pending.confidence) == 0.4


def test_report_without_opinions(db):
    assert import_report(db, META, []) == 0
    assert db.query(Report).count() == 1
    assert db.query(Opinion).count() == 0


def test_invalid_direction_rolls_back(db):
    bad = dict(OPINIONS[0], direction="STRONG_BUY")
    with pytest.raises(ValueError):
        import_report(db, META, [bad])
    # 报告与观点都不应留下
    assert db.query(Report).count() == 0
    assert db.query(Opinion).count() == 0


def test_retry_after_rollback(db):
    bad = dict(OPINIONS[0], direction="STRONG_BUY")
    with pytest.raises(ValueError):
        import_report(db, META, [bad])
    assert import_report(db, META, OPINIONS) == 2
    assert db.query(Report).count() == 1


def test_unknown_variety_rejected(db):
    bad = dict(OPINIONS[0], variety_code="XX")
    with pytest.raises(ValueError):
        import_report(db, META, [bad])
    assert db.query(Report).count() == 0


def test_preinserted_report_not_duplicated(db):
    """模拟并发：报告已存在时只补观点。"""
    inst = Institution(name=META["institution"])
    db.add(inst)
    db.flush()
    db.add(Report(institution_id=inst.id, report_date=date(2024, 3, 29),
                  file_hash=META["file_hash"], report_no=META["report_no"]))
    db.commit()
    assert import_report(db, META, OPINIONS) == 2
    assert db.query(Report).count() == 1
