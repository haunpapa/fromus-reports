# -*- coding: utf-8 -*-
"""시세표 (hublib.quotes) — 네트워크 없이, 받아 온 값의 정리와 기준일 표시만 검증한다."""
import datetime
import json
import os
import sys

import pytest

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


def _bars(*bars, latest=None, prev=None):
    return {"bars": list(bars), "latest": latest, "prev": prev}


def test_foreign_change_is_against_the_previous_bar():
    from hublib.quotes import last_change
    assert last_change(_bars(("2026-12-17", 200.0), ("2026-12-18", 205.5))) == [205.5, 2.75, "2026-12-18"]
    assert last_change(_bars(("2026-12-18", 10.0))) == [10.0, None, "2026-12-18"], "견줄 전날이 없으면 등락률을 비운다"
    assert last_change(_bars()) is None


def test_blank_last_bar_is_filled_from_the_market_price():
    """2026-12-23 새벽: 야후가 일본 종목의 12/22 줄을 비워 보내 하루 전 값으로 되돌아갔다"""
    from hublib.quotes import last_change
    kioxia = _bars(("2026-12-18", 9623.0), ("2026-12-21", 9296.0), ("2026-12-22", None), latest=("2026-12-22", 9150.0))
    assert last_change(kioxia) == [9150.0, -1.57, "2026-12-22"]


def test_blank_day_in_between_is_not_read_as_one_day_change():
    from hublib.quotes import last_change
    assert last_change(_bars(("2026-12-21", 9296.0), ("2026-12-22", None), ("2026-12-23", 9100.0))) == [9100.0, None, "2026-12-23"]


def test_futures_use_the_previous_close_of_the_same_contract():
    """2026-12-22: 구리의 지난 줄은 12월물, 오늘 줄은 3월물이라 내린 날이 +0.96% 로 나갔다"""
    from hublib.quotes import last_change
    assert last_change(_bars(("2026-12-22", 5.468), latest=("2026-12-22", 5.468), prev=5.4825)) == [5.47, -0.26, "2026-12-22"]


class _FakeTicker:
    asked = []

    def __init__(self, ticker):
        self.ticker = ticker

    def history(self, period, interval, auto_adjust):
        import pandas as pd
        assert interval == "1d" and auto_adjust is False
        _FakeTicker.asked.append((self.ticker, period))
        if self.ticker == "BAD":
            raise RuntimeError("no data")
        rows = {"HG=F": [("2026-12-22", 5.468)], "285A.T": [("2026-12-21", 9296.0), ("2026-12-22", float("nan"))]}[self.ticker]
        return pd.DataFrame({"Close": [c for _, c in rows]}, index=pd.to_datetime([d for d, _ in rows]))

    def get_history_metadata(self):
        import pandas as pd
        return {"HG=F": {"regularMarketPrice": 5.468, "regularMarketTime": pd.Timestamp("2026-12-22 11:02", tz="America/New_York"), "chartPreviousClose": 5.4825},
                "285A.T": {"regularMarketPrice": 9150.0, "regularMarketTime": pd.Timestamp("2026-12-22 15:30", tz="Asia/Tokyo"), "chartPreviousClose": 8820.0}}[self.ticker]


def test_yahoo_answer_is_read_per_ticker(monkeypatch):
    import types
    from hublib import quotes
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=_FakeTicker))
    monkeypatch.setattr(_FakeTicker, "asked", [])
    got = quotes.fetch_foreign({"구리": "HG=F", "키옥시아": "285A.T", "없는종목": "BAD"}, _utc(22, 16, 15))
    assert got == {"구리": [5.47, -0.26, "2026-12-22", "$", True], "키옥시아": [9150.0, -1.57, "2026-12-22", "¥", False]}, "한 종목이 실패해도 나머지는 싣는다"
    assert ("HG=F", "1d") in _FakeTicker.asked and ("285A.T", "7d") in _FakeTicker.asked


def _utc(day, h, m=0):
    return datetime.datetime(2026, 12, day, h, m, tzinfo=datetime.timezone.utc)


def test_foreign_quotes_carry_currency_and_state():
    from hublib.quotes import fetch_foreign
    prices = {"AAPL": _bars(("2026-12-21", 200.0), ("2026-12-22", 210.0)), "285A.T": _bars(("2026-12-18", 1000.0), ("2026-12-21", 990.0))}
    tickers = {"애플": "AAPL", "키옥시아": "285A.T"}
    got = fetch_foreign(tickers, _utc(22, 16), lambda _t: prices)
    assert got == {"애플": [210.0, 5.0, "2026-12-22", "$", True], "키옥시아": [990.0, -1.0, "2026-12-21", "¥", False]}
    assert fetch_foreign(tickers, _utc(23, 1), lambda _t: prices)["애플"][-1] is False, "아침 자동 갱신 때는 미국 장이 끝나 있다"


@pytest.mark.parametrize("ticker, day, still_open, closed", [
    ("NVDA", "2026-12-22", _utc(22, 21, 15), _utc(22, 21, 45)),              # 16:00 EST = 21:00 UTC, 확정까지 30분
    ("285A.T", "2026-12-22", _utc(22, 6, 45), _utc(22, 7, 15)),              # 15:30 JST = 06:30 UTC
    ("BTC-USD", "2026-12-22", _utc(22, 23, 59), _utc(23, 0, 45)),            # 하루가 UTC 자정에 끝난다
    ("GC=F", "2026-12-22", _utc(23, 3), _utc(23, 5, 45)),                    # 야후 기준 뉴욕 자정
])
def test_each_market_closes_at_its_own_time(ticker, day, still_open, closed):
    from hublib.quotes import is_closed
    assert not is_closed(ticker, day, still_open) and is_closed(ticker, day, closed)


def test_us_close_follows_daylight_saving():
    from hublib.quotes import is_closed
    at = datetime.datetime(2026, 7, 1, 20, 45, tzinfo=datetime.timezone.utc)      # 여름에는 20:00 UTC 에 끝난다
    assert is_closed("NVDA", "2026-07-01", at) and not is_closed("NVDA", "2026-12-22", _utc(22, 20, 45))


def test_foreign_failure_returns_empty(monkeypatch):
    from hublib import quotes
    def boom(_tickers):
        raise RuntimeError("network")
    assert quotes.fetch_foreign({"애플": "AAPL"}, _utc(22, 16), boom) == {}


def test_foreign_tickers_come_from_chat_and_fixed_list():
    from hublib.quotes import foreign_tickers
    t = foreign_tickers({"stocks": {"애플": {"market": "US", "ticker": "AAPL"}, "삼성전자": {"market": "KR", "ticker": "005930"}}})
    assert t["애플"] == "AAPL" and "삼성전자" not in t and t["아이온큐"] == "IONQ"
