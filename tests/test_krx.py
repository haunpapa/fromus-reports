# -*- coding: utf-8 -*-
"""거래소 시세 스냅샷 (hublib.krx) — 원본 파일 모양은 2026-12 실제 파일에서 옮겼다. 네트워크 없음."""
import datetime
import io
import os
import socket
import sys
import time
import urllib.error

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = datetime.timezone(datetime.timedelta(hours=9))
HEAD = "\ufeff,Code,ISU_CD,Name,Market,Dept,Close,ChangeCode,Changes,{ratio},Open,High,Low,Volume,Amount,Marcap,Stocks,MarketId\n"
FILLED = ("0,005930,KR7005930003,삼성전자,KOSPI,,178900,2,-6700,-3.61,183900,185600,178000,14124846,2545932979950,1045899242971200,5846278608,STK\n"
          "1,000660,KR7000660001,SK하이닉스,KOSPI,,1182000,2,-65000,-5.21,1228000,1242000,1170000,1764513,2106069399500,835436527926000,706799093,STK\n")
BLANK = ("0,005930,KR7005930003,삼성전자,KOSPI,,-,0,,,,,,,,,5846278608,STK\n"
         "1,000660,KR7000660001,SK하이닉스,KOSPI,,-,0,,,,,,,,,706799093,STK\n")
DAY = datetime.date(2026, 12, 22)
# 2026-12-17 20:15 파일 — Close 는 시간외 가격이고 시가총액/주식수가 공식 종가(179,000·1,224,000)다
AFTER_HOURS = ("0,005930,KR7005930003,삼성전자,KOSPI,,181000,1,7000,4.02,176000,181500,175000,17487700,3100000000000,1046483812000000,5846278608,STK\n"
               "1,000660,KR7000660001,SK하이닉스,KOSPI,,1243000,1,67000,5.7,1190000,1250000,1180000,2470000,3000000000000,865122089832000,706799093,STK\n")


def _csv(body, ratio="ChagesRatio"):
    return HEAD.format(ratio=ratio) + body


@pytest.mark.parametrize("ratio", ["ChagesRatio", "ChangesRatio", "ChangeRatio"])
def test_change_rate_is_read_under_every_column_name(ratio):
    """2026-12: 라이브러리가 항목 이름을 바꾸자 배포 서버에서만 모든 종목이 0.00% 로 나갔다"""
    from hublib.krx import parse
    samsung = parse(_csv(FILLED, ratio))["rows"][0]
    assert (samsung["name"], samsung["code"], samsung["close"], samsung["change_1d"]) == ("삼성전자", "005930", 178900, -3.61)


def test_unknown_column_is_missing_not_zero():
    from hublib.krx import parse
    assert parse(_csv(FILLED, "새이름"))["rows"][0]["change_1d"] is None, "못 읽은 것을 보합으로 적지 않는다"


def test_blank_morning_file_falls_back_to_last_filled_day():
    """원본은 아침에 값 없이 만들어지고 낮에 채워진다 — 그사이 빌드하면 직전 거래일 값을 쓴다"""
    from hublib.krx import find_snapshot
    files = {"2026-12-22": _csv(BLANK), "2026-12-21": _csv(FILLED)}
    got = find_snapshot(DAY, files.get)
    assert got["date"] == "2026-12-21" and [r["close"] for r in got["rows"]] == [178900, 1182000]


def test_holidays_without_files_are_skipped_and_nothing_found_is_empty():
    from hublib.krx import find_snapshot
    assert find_snapshot(DAY, {"2026-12-16": _csv(FILLED)}.get)["date"] == "2026-12-16"
    assert find_snapshot(DAY, lambda _d: None) == {"date": "", "rows": [], "after_hours": False}


def test_after_hours_file_gives_the_official_close():
    """마감 뒤에 만든 파일은 Close 에 시간외 가격이 든 날이 있다 (36거래일 중 6일)"""
    from hublib.krx import parse
    got = parse(_csv(AFTER_HOURS))
    assert got["after_hours"] is True
    assert [(r["close"], r["change_1d"]) for r in got["rows"]] == [(179000, 2.87), (1224000, 4.08)]
    assert parse(_csv(FILLED))["after_hours"] is False


def test_one_odd_share_count_does_not_rewrite_the_price():
    """어긋난 종목이 드물면 시간외 파일이 아니라 그 종목의 주식수가 바뀐 것으로 보고 Close 를 그대로 쓴다"""
    from hublib.krx import parse
    normal = "".join(f"{i},{i:06d},K,종목{i},KOSPI,,1000,1,10,1.01,1,1,1,1,1,1000000,1000,STK\n" for i in range(1, 60))
    odd = "60,000060,K,분할주,KOSPI,,1000,1,10,1.01,1,1,1,1,1,1000000,5000,STK\n"
    got = parse(_csv(normal + odd))
    assert got["after_hours"] is False and got["rows"][-1]["close"] == 1000


def _opener(replies):
    left = list(replies)
    def opener(request, timeout):
        assert timeout, "응답 없는 서버에서 빌드가 멈추지 않게 제한 시간을 준다"
        opener.urls.append(request.full_url)
        reply = left.pop(0)
        if isinstance(reply, int):
            raise urllib.error.HTTPError(request.full_url, reply, "x", {}, None)
        return io.BytesIO(reply)
    opener.urls = []
    return opener


def _wire(monkeypatch, *replies):
    from hublib import krx
    opener = _opener(replies)
    monkeypatch.setattr(krx.urllib.request, "urlopen", opener)
    monkeypatch.setattr(krx, "RETRY_WAIT", 0)
    return krx, opener


def test_download_reads_the_file_of_that_day(monkeypatch):
    krx, opener = _wire(monkeypatch, _csv(FILLED).encode("utf-8"))
    assert krx.parse(krx.download("2026-12-22"))["rows"][0]["close"] == 178900
    assert opener.urls[0].startswith("https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/") and opener.urls[0].endswith("/krx/2026-12-22.csv")


def test_missing_file_is_none_and_errors_are_retried_once(monkeypatch):
    krx, _ = _wire(monkeypatch, 404)
    assert krx.download("2026-12-20") is None
    krx, _ = _wire(monkeypatch, 503, _csv(FILLED).encode("utf-8"))
    assert krx.download("2026-12-22")
    krx, _ = _wire(monkeypatch, 503, 503)
    with pytest.raises(urllib.error.HTTPError):
        krx.download("2026-12-22")


def test_one_unreachable_day_does_not_lose_the_table():
    from hublib.krx import find_snapshot
    def fetch(day):
        if day == "2026-12-22":
            raise OSError("429")
        return _csv(FILLED)
    assert find_snapshot(DAY, fetch)["date"] == "2026-12-21"


def test_source_down_gives_up_quickly():
    from hublib import krx
    tried = []
    def fetch(day):
        tried.append(day)
        raise OSError("down")
    with pytest.raises(OSError):
        krx.find_snapshot(DAY, fetch)
    assert len(tried) == krx.MAX_FAILURES


BARS = b'''<?xml version="1.0" encoding="EUC-KR" ?><protocol><chartdata symbol="005930">
  <item data="20261221|180500|187200|177300|186200|19890148" /><item data="20261222|183900|185600|177500|177600|14124846" /></chartdata></protocol>'''


def test_daily_volume_is_read_from_the_chart(monkeypatch):
    krx, opener = _wire(monkeypatch, BARS, BARS, 503, 503)
    assert krx.daily_volume("005930", "2026-12-22") == 14124846 and opener.urls[0].endswith("symbol=005930")
    assert krx.daily_volume("005930", "2026-12-18") is None
    assert krx.daily_volume("005930", "2026-12-22") is None, "받지 못하면 모름"


def test_silent_server_does_not_hang_the_build(monkeypatch):
    from hublib import krx
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0)); server.listen()
        monkeypatch.setattr(krx, "BARS_URL", f"http://127.0.0.1:{server.getsockname()[1]}/{{}}")
        monkeypatch.setattr(krx, "TIMEOUT", 0.2)
        monkeypatch.setattr(krx, "RETRY_WAIT", 0)
        began = time.monotonic()
        assert krx.is_settled(_snap(), _at(22, 0)) is None and time.monotonic() - began < 5


def _at(h, m, day=22):
    return datetime.datetime(2026, 12, day, h, m, tzinfo=KST)


def _snap():
    from hublib.krx import parse
    return {"date": "2026-12-22", **parse(_csv(FILLED))}


def test_snapshot_is_settled_when_volume_reached_the_daily_total():
    from hublib.krx import is_settled
    final = {"005930": 14124846, "000660": 1761304}
    assert is_settled(_snap(), _at(22, 0), lambda code, _day: final[code]) is True
    assert is_settled(_snap(), _at(10, 0, day=23), lambda code, _day: final[code]) is True


def test_afternoon_snapshot_read_in_the_evening_is_not_a_close():
    """2026-12-22 20:55 배포가 14:31 값(179,100원)을 '종가'로 적었다. 실제 종가는 178,900원"""
    from hublib.krx import is_settled
    assert is_settled(_snap(), _at(20, 55), lambda _c, _d: 99_000_000) is False


def test_after_hours_file_is_settled_without_asking():
    from hublib.krx import is_settled, parse
    def never(*_a):
        raise AssertionError("시간외 가격이 들어 있으면 이미 마감 뒤다")
    assert is_settled({"date": "2026-12-22", **parse(_csv(AFTER_HOURS))}, _at(18, 0), never) is True


def test_settled_needs_most_of_the_big_stocks():
    from hublib.krx import is_settled
    assert is_settled(_snap(), _at(22, 0), lambda code, _d: 1 if code == "005930" else 99_000_000) is False


def test_during_the_session_nothing_is_settled():
    from hublib.krx import is_settled
    assert is_settled(_snap(), _at(14, 0), lambda _c, _d: 1) is False


def test_settled_is_unknown_when_daily_bars_are_unavailable():
    from hublib.krx import is_settled
    assert is_settled(_snap(), _at(22, 0), lambda _c, _d: None) is None


def test_snapshot_is_downloaded_once_and_falls_back_to_library(monkeypatch):
    import pandas as pd
    from hublib import krx, momentum
    calls = {"n": 0}
    def broken(_day):
        calls["n"] += 1
        raise OSError("network")
    frame = pd.DataFrame([{"Name": "삼성전자", "Code": "5930", "Market": "KOSPI", "Close": 70000, "ChangesRatio": 1.5, "Amount": 1.0, "Marcap": 1.0, "Volume": 1.0}])
    monkeypatch.setattr(krx, "download", broken)
    monkeypatch.setattr(momentum, "_ensure_finance_datareader", lambda: type("F", (), {"StockListing": staticmethod(lambda _m: frame)}))
    krx.snapshot.cache_clear()
    try:
        got = krx.snapshot()
        tried = calls["n"]
        assert krx.snapshot() is got and momentum._load_krx_listing() is got["rows"] and calls["n"] == tried, "빌드당 한 번만 받는다"
        assert got["date"] == "" and got["rows"][0]["code"] == "005930" and got["rows"][0]["change_1d"] == 1.5
    finally:
        krx.snapshot.cache_clear()
