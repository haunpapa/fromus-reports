# -*- coding: utf-8 -*-
"""시세표 (hublib.quotes) — 네트워크 없이, 받아 온 값의 정리와 기준일 표시만 검증한다."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = datetime.timezone(datetime.timedelta(hours=9))


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["NAVER", "현대차"], fallback=False)


def test_korean_quotes_use_hub_names_and_carry_market_date():
    from hublib.quotes import build_quotes
    q = build_quotes([{"name": "NAVER", "close": 201000.0, "change_1d": -1.234}, {"name": "현대차", "close": 0, "change_1d": 1.0}],
                     [{"name": "KODEX 200", "close": 80160.0, "change_1d": -2.73}], {}, _book(),
                     "2026-12-21", datetime.datetime(2026, 12, 22, 7, 30, tzinfo=KST))
    assert q["kr"] == {"네이버": [201000, -1.23], "KODEX 200": [80160, -2.73]}, "종가 0 은 거래정지·오류라 싣지 않는다"
    assert q["asof"] == {"date": "2026-12-21", "intraday": False} and q["listed"] == 1, "ETF 만 받은 날을 구분한다"


def test_intraday_build_is_labelled():
    from hublib.quotes import market_asof
    at = lambda h, m: datetime.datetime(2026, 12, 22, h, m, tzinfo=KST)
    assert market_asof("2026-12-22", at(11, 0)) == {"date": "2026-12-22", "intraday": True}
    assert market_asof("2026-12-22", at(15, 45)) == {"date": "2026-12-22", "intraday": False}
    assert market_asof("2026-12-21", at(11, 0)) == {"date": "2026-12-21", "intraday": False}


def test_no_listing_means_no_date_claim():
    from hublib.quotes import build_quotes
    q = build_quotes([], [], {}, _book(), "2026-12-21", datetime.datetime(2026, 12, 22, 7, 30, tzinfo=KST))
    assert q["kr"] == {} and q["asof"]["date"] == ""


def test_foreign_quotes_from_close_history():
    from hublib.quotes import last_changes
    got = last_changes({"애플": [("2026-12-17", 200.0), ("2026-12-18", 205.5)], "신규": [("2026-12-18", 10.0)], "없음": []})
    assert got == {"애플": [205.5, 2.75, "2026-12-18"]}


def test_foreign_quotes_carry_currency():
    from hublib.quotes import fetch_foreign
    prices = {"AAPL": [("2026-12-18", 200.0), ("2026-12-21", 210.0)], "285A.T": [("2026-12-18", 1000.0), ("2026-12-21", 990.0)]}
    got = fetch_foreign({"애플": "AAPL", "키옥시아": "285A.T"}, lambda _t: prices)
    assert got == {"애플": [210.0, 5.0, "2026-12-21", "$"], "키옥시아": [990.0, -1.0, "2026-12-21", "¥"]}


def test_foreign_failure_returns_empty(monkeypatch):
    from hublib import quotes
    def boom(_tickers):
        raise RuntimeError("network")
    assert quotes.fetch_foreign({"애플": "AAPL"}, boom) == {}


def test_foreign_tickers_come_from_chat_and_fixed_list():
    from hublib.quotes import foreign_tickers
    t = foreign_tickers({"stocks": {"애플": {"market": "US", "ticker": "AAPL"}, "삼성전자": {"market": "KR", "ticker": "005930"}}})
    assert t["애플"] == "AAPL" and "삼성전자" not in t and t["아이온큐"] == "IONQ"
