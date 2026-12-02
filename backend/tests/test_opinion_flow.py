"""观点导入 → 快照 → 接口 的端到端测试（不依赖真实数据）。"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.api.overview import overview  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import Opinion, Report, Variety  # noqa: E402
from app.services.opinion_importer import derive_file_hash, import_payload  # noqa: E402
from app.services.sentiment import rebuild_day  # noqa: E402

PAYLOAD = [
    {
        "institution": "宝城期货", "report_date": "2024-03-29",
        "report_no": "210703", "title": "螺纹钢日报",
        "opinions": [{"variety_code": "RB", "horizon": "short", "direction": "BULL",
                      "confidence": 0.8, "reason": "库存去化", "evidence": "逢低做多"}],
    },
    {
        "institution": "一德期货", "report_date": "2024-03-29",
        "report_no": "232410", "title": "黑色日报",
        "opinions": [{"variety_code": "RB", "horizon": "short", "direction": "BULL",
                      "confidence": 0.7, "evidence": "需求改善"}],
    },
    {
        "institution": "五矿期货", "report_date": "2024-03-29",
        "report_no": "215964", "title": "钢材早评",
        "opinions": [{"variety_code": "RB", "horizon": "short", "direction": "BEAR",
                      "confidence": 0.9, "evidence": "库存累积"}],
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


def test_file_hash_is_stable_without_raw_file():
    a = derive_file_hash("宝城期货", "2024-03-29", "210703", "螺纹钢日报")
    b = derive_file_hash("宝城期货", "2024-03-29", "210703", "螺纹钢日报")
    assert a == b and len(a) == 64


def test_import_opinions_then_rebuild_and_overview(db):
    stats = import_payload(db, PAYLOAD)
    assert stats["reports"] == 3
    assert stats["opinions"] == 3
    assert db.query(Report).count() == 3
    assert db.query(Opinion).count() == 3

    rebuilt = rebuild_day(db, date(2024, 3, 29), "RB")
    assert rebuilt == 1

    data = overview(variety="RB", date="2024-03-29", db=db)["data"]
    assert data["bull"] == 2
    assert data["bear"] == 1
    assert data["flat"] == 0
    assert data["consensusIndex"] == 33.3   # (2-1)/3*100
    assert data["institutionCount"] == 3


def test_reimport_is_idempotent(db):
    import_payload(db, PAYLOAD)
    stats = import_payload(db, PAYLOAD)
    assert stats["opinions"] == 0
    assert stats["duplicates"] == 3
    assert db.query(Report).count() == 3
    assert db.query(Opinion).count() == 3
