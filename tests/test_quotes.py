# -*- coding: utf-8 -*-
"""시세표 (hublib.quotes) — 네트워크 없이, 받아 온 값의 정리와 기준일 표시만 검증한다."""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = datetime.timezone(datetime.timedelta(hours=9))


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["NAVER", "현대차"], fallback=False)


CLOSE = {"date": "2026-12-21", "intraday": False}
NONE = {"asof": {"date": "", "intraday": None}, "rows": []}


def test_korean_quotes_use_hub_names_and_carry_market_date():
    from hublib.quotes import build_quotes
    listing = {"asof": CLOSE, "rows": [{"name": "NAVER", "close": 201000.0, "change_1d": -1.234}, {"name": "현대차", "close": 0, "change_1d": 1.0}]}
    q = build_quotes(listing, NONE, {}, _book())
    assert q["kr"] == {"네이버": [201000, -1.23]}, "종가 0 은 거래정지·오류라 싣지 않는다"
    assert q["asof"] == CLOSE and q["listed"] == 1


def test_etfs_keep_their_own_date():
    """ETF 는 빌드한 순간의 값이라, 거래소 파일이 아직 어제 것인 낮에는 날짜가 서로 다르다"""
    from hublib.quotes import build_quotes
    live = {"date": "2026-12-22", "intraday": True}
    q = build_quotes({"asof": CLOSE, "rows": []}, {"asof": live, "rows": [{"name": "KODEX 200", "close": 80160.0, "change_1d": -2.73}]}, {}, _book())
    assert q["etf"] == {"KODEX 200": [80160, -2.73]} and q["etf_asof"] == live
    assert q["kr"] == {} and q["listed"] == 0, "ETF 만 받은 날을 구분한다"


def test_missing_change_rate_is_not_written_as_zero():
    from hublib.quotes import build_quotes
    q = build_quotes({"asof": CLOSE, "rows": [{"name": "현대차", "close": 316000.0, "change_1d": None}]}, NONE, {}, _book())
    assert q["kr"] == {"현대차": [316000, None]}


def test_date_label_has_three_states():
    from hublib.quotes import as_of
    assert as_of("2026-12-22", True) == {"date": "2026-12-22", "intraday": False}
    assert as_of("2026-12-22", False) == {"date": "2026-12-22", "intraday": True}
    assert as_of("2026-12-22", None) == {"date": "2026-12-22", "intraday": None}, "확인하지 못했으면 종가라고도 장중이라고도 하지 않는다"
    assert as_of("", True) == {"date": "", "intraday": None}


def _etf_source(monkeypatch, last_bar):
    from hublib import krx
    listing = json.dumps({"result": {"etfItemList": [{"itemcode": "069500", "itemname": "KODEX 200 ", "nowVal": 80160, "changeRate": -2.73},
                                                     {"itemcode": "1", "itemname": "등락모름", "nowVal": 100}]}}, ensure_ascii=False)
    monkeypatch.setattr(krx, "fetch_text", lambda _url, _encoding="utf-8-sig": listing)
    monkeypatch.setattr(krx, "daily_bars", lambda _code: {"2026-12-18": 1.0, last_bar: 1.0})


def test_etf_date_comes_from_its_own_daily_bars(monkeypatch):
    from hublib import quotes
    at = lambda h, m: datetime.datetime(2026, 12, 22, h, m, tzinfo=KST)
    _etf_source(monkeypatch, "2026-12-22")
    got = quotes.fetch_etfs(at(11, 0))
    assert got["asof"] == {"date": "2026-12-22", "intraday": True}
    assert got["rows"] == [{"name": "KODEX 200", "close": 80160.0, "change_1d": -2.73}, {"name": "등락모름", "close": 100.0, "change_1d": None}]
    assert quotes.fetch_etfs(at(15, 39))["asof"]["intraday"] is True
    assert quotes.fetch_etfs(at(15, 40))["asof"] == {"date": "2026-12-22", "intraday": False}
    _etf_source(monkeypatch, "2026-12-21")
    assert quotes.fetch_etfs(at(8, 0))["asof"] == {"date": "2026-12-21", "intraday": False}


def test_etf_failure_returns_empty(monkeypatch):
    from hublib import krx, quotes
    def boom(*_a):
        raise OSError("network")
    monkeypatch.setattr(krx, "fetch_text", boom)
    assert quotes.fetch_etfs(datetime.datetime(2026, 12, 22, 11, 0, tzinfo=KST)) == NONE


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
