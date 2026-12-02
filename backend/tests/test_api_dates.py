"""非交易日回退测试：overview / views / ranking 三个接口日期规则一致。"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.api.overview import overview  # noqa: E402
from app.api.ranking import ranking  # noqa: E402
from app.api.views import views  # noqa: E402
from app.api.history import history  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import DailyPrice, DailySentiment, Institution, Report, Variety  # noqa: E402


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([Variety(code="RB", name="螺纹钢"), Variety(code="CU", name="沪铜")])
    # 3-21、3-22 有数据；3-23（周六）、3-24（周日）没有；3-25 恢复
    rows = [
        ("RB", date(2024, 3, 21), 4, 6, 4, -14.3),
        ("RB", date(2024, 3, 22), 5, 5, 4, 0.0),
        ("RB", date(2024, 3, 25), 6, 4, 4, 14.3),
        ("CU", date(2024, 3, 22), 7, 3, 4, 28.6),
    ]
    for code, d, bull, bear, flat, idx in rows:
        session.add(DailySentiment(
            variety_code=code, trade_date=d, bull_count=bull, bear_count=bear,
            flat_count=flat, institution_count=bull + bear + flat,
            report_count=10, consensus_index=idx,
        ))
    session.add(DailyPrice(variety_code="RB", trade_date=date(2024, 3, 22),
                           close_price=3580.0, change_pct=0.5, sample_count=3))
    session.commit()
    yield session
    session.close()


def body(resp):
    assert resp["code"] == 0
    return resp["data"]


def test_overview_falls_back_to_previous_trading_day(db):
    data = body(overview(variety="RB", date="2024-03-23", db=db))
    assert data["date"] == "2024-03-22"          # 实际交易日
    assert data["requestedDate"] == "2024-03-23"  # 用户选择
    assert data["bull"] == 5 and data["consensusIndex"] == 0.0
    assert data["closePrice"] == 3580.0
    assert data["delta"] == 14.3      # 0.0 - (-14.3)
    assert data["parseRate"] is None  # 没有研报记录


def test_overview_uses_requested_day_when_trading(db):
    data = body(overview(variety="RB", date="2024-03-25", db=db))
    assert data["date"] == "2024-03-25"
    assert data["bull"] == 6


def test_overview_empty_when_before_all_data(db):
    data = body(overview(variety="RB", date="2024-03-01", db=db))
    assert data["date"] is None
    assert data["consensusIndex"] is None
    assert data["bull"] == 0


def test_views_same_date_as_overview(db):
    ov = body(overview(variety="RB", date="2024-03-23", db=db))
    vw = body(views(variety="RB", date="2024-03-23", db=db))
    assert vw["date"] == ov["date"] == "2024-03-22"
    assert vw["requestedDate"] == "2024-03-23"


def test_views_empty_date_when_no_history(db):
    vw = body(views(variety="RB", date="2024-03-01", db=db))
    assert vw["date"] is None
    assert vw["total"] == 0


def test_ranking_falls_back_and_returns_date(db):
    resp = ranking(date="2024-03-23", type="bull", limit=10, db=db)
    assert resp["code"] == 0
    assert resp["date"] == "2024-03-22"          # 与 data 同级
    assert resp["requestedDate"] == "2024-03-23"
    assert len(resp["data"]) == 2                 # data 仍是数组
    assert resp["data"][0]["consensusIndex"] >= resp["data"][1]["consensusIndex"]


def test_ranking_empty_when_no_history(db):
    resp = ranking(date="2024-03-01", type="bull", limit=10, db=db)
    assert resp["date"] is None
    assert resp["data"] == []


def test_ranking_bear_order(db):
    resp = ranking(date="2024-03-22", type="bear", limit=10, db=db)
    assert resp["data"][0]["variety"] == "RB"  # RB=0, CU=28.6 → 升序 RB 在前


def test_history_returns_reports_array(db):
    data = body(history(variety="RB", start="2024-03-21", end="2024-03-25", db=db))
    assert data["reports"] == [10, 10, 10]      # 与 t_daily_sentiment.report_count 对应
    assert len(data["dates"]) == 3


def test_overview_parse_rate_from_reports(db):
    inst = Institution(name="宝城期货")
    db.add(inst)
    db.flush()
    for i, status in enumerate(["ok", "ok", "failed"]):
        db.add(Report(institution_id=inst.id, report_date=date(2024, 3, 22),
                      report_no=f"r{i}", file_hash=f"h{i}", parse_status=status))
    db.commit()

    data = body(overview(variety="RB", date="2024-03-22", db=db))
    assert data["parseRate"] == 66.7            # 2/3
