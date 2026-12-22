# -*- coding: utf-8 -*-
"""종목 화면의 주가 그래프 자료 (hublib.charts) — 네트워크 없이."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime(2026, 12, 23, 7, 30, tzinfo=KST)
SETTLED = {"date": "2026-12-22", "intraday": False}


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["NAVER", "현대차"], fallback=False)


def _csv(*rows):
    head = "Code,Name,Market,Close,Changes,ChangesRatio,Volume,Amount,Marcap,Stocks"
    return "\n".join([head, *(f"{c},{n},KOSPI,{close},{chg},0,1,1,{close * 10},10" for c, n, close, chg in rows)])


def _kr(bars, files, **kw):
    from hublib.charts import korean_closes
    return korean_closes({"삼성전자": "005930"}, since="2026-12-01", now=kw.get("now", NOW), asof=kw.get("asof", SETTLED),
                         bars_of=lambda code: bars, files_of=lambda days: files)


def test_official_close_replaces_after_hours_price():
    """네이버 일봉 177,600원은 야간 거래 가격이다. 화면 위 시세(178,900원)와 같아야 한다."""
    files = {"2026-12-21": {"005930": [185600, 178100]}, "2026-12-22": {"005930": [178900, 185600]}}
    assert _kr([("2026-12-21", 186200), ("2026-12-22", 177600)], files) == {"삼성전자": {"d": ["2026-12-21", "2026-12-22"], "v": [185600, 178900]}}


def test_missing_or_intraday_file_is_filled_from_next_day():
    """12-03 파일은 비었고 09-08 파일은 장중에 만들어졌다 — 다음 날 파일의 전일 종가가 맞는 값이다."""
    files = {"2026-12-03": {}, "2026-12-04": {"005930": [101, 100]}}
    assert _kr([("2026-12-03", 101), ("2026-12-04", 101)], files)["삼성전자"]["v"] == [100, 101]
    early = {"2026-12-03": {"005930": [102, 98]}, "2026-12-04": {"005930": [101, 100]}}
    assert _kr([("2026-12-03", 100.3), ("2026-12-04", 101)], early)["삼성전자"]["v"] == [100, 101]


def test_last_close_is_the_one_on_the_quote_line():
    """지씨지놈은 야간 거래가 공식 종가보다 12% 낮았다 — 같은 화면의 시세(15,760원)와 그래프 끝이 달라 보이면 안 된다."""
    files = {"2026-12-22": {"005930": [15760, 15000]}}
    assert _kr([("2026-12-21", 15000), ("2026-12-22", 13920)], files)["삼성전자"]["v"] == [15000, 15760]


def test_single_day_after_hours_swing_uses_the_agreed_close():
    files = {"2026-12-16": {"005930": [100, 99]}, "2026-12-17": {"005930": [108, 100]}, "2026-12-18": {"005930": [110, 108]}, "2026-12-21": {"005930": [111, 110]}}
    bars = [("2026-12-16", 100), ("2026-12-17", 101), ("2026-12-18", 110), ("2026-12-21", 111), ("2026-12-22", 112)]
    assert _kr(bars, files)["삼성전자"]["v"] == [100, 108, 110, 111, 112]


def test_rights_offering_keeps_adjusted_price():
    """권리락 전 값(107원)은 여러 날 내리 일봉보다 높다 — 하루만 어긋난 것과 구분한다."""
    days = _days(16)
    files = {d: {"005930": [107, 107] if i < 8 else [100, 100]} for i, d in enumerate(days)}
    assert _kr([(d, 100) for d in days], files)["삼성전자"]["v"] == [100] * 16


def test_split_keeps_adjusted_price():
    """LS ELECTRIC 5분의 1 액면분할 — 파일의 분할 전 값(788,000원)을 쓰면 그래프가 절벽이 된다."""
    files = {"2026-12-10": {"005930": [788000, 799000]}, "2026-12-11": {"005930": [179200, 157600]}}
    assert _kr([("2026-12-09", 159000), ("2026-12-10", 157500), ("2026-12-11", 179000)], files)["삼성전자"]["v"] == [159000, 157600, 179200]


def test_open_market_day_is_left_out():
    bars = [("2026-12-21", 100), ("2026-12-22", 101), ("2026-12-23", 103)]
    assert _kr(bars, {}, now=NOW.replace(hour=11))["삼성전자"]["d"][-1] == "2026-12-22"
    assert _kr(bars, {}, now=NOW.replace(hour=16))["삼성전자"]["d"][-1] == "2026-12-23"


def test_intraday_snapshot_is_not_called_a_close():
    files = {"2026-12-22": {"005930": [102, 100]}}
    got = _kr([("2026-12-21", 100), ("2026-12-22", 101)], files, asof={"date": "2026-12-22", "intraday": True})
    assert got["삼성전자"]["v"] == [100, 101], "장중에 만든 파일의 값 대신 일봉을 쓴다"


def test_range_starts_with_first_report_and_needs_two_points():
    assert _kr([("2026-11-30", 90), ("2026-12-01", 100), ("2026-12-02", 101)], {})["삼성전자"]["d"][0] == "2026-12-01"
    assert _kr([("2026-12-22", 101)], {}) == {}


def test_one_failed_stock_does_not_drop_the_rest():
    from hublib.charts import korean_closes

    def bars(code):
        if code == "1":
            raise OSError("응답 없음")
        return [("2026-12-21", 100), ("2026-12-22", 101)]
    assert list(korean_closes({"가": "1", "나": "2"}, since="2026-12-01", now=NOW, asof=SETTLED, bars_of=bars, files_of=lambda d: {})) == ["나"]


def test_files_are_downloaded_once_and_recent_days_again(tmp_path):
    from hublib.charts import exchange_files
    asked = []

    def download(day):
        asked.append(day)
        return None if day == "2026-12-10" else _csv(("005930", "삼성전자", 100, 5))
    path, days = str(tmp_path / "krx.json.gz"), ["2026-12-10", "2026-12-11", "2026-12-22"]
    got = exchange_files(days, NOW.date(), path, download)
    assert got["2026-12-11"] == {"005930": [100, 95]} and got["2026-12-10"] == {}
    asked.clear()
    assert exchange_files(days, NOW.date(), path, download) == got
    assert asked == ["2026-12-22"], "며칠 지난 파일은 다시 받지 않는다. 최근 파일은 마감 뒤 값으로 바뀔 수 있어 다시 받는다"


def test_file_failure_keeps_what_was_saved(tmp_path):
    from hublib.charts import exchange_files
    path = str(tmp_path / "krx.json.gz")
    exchange_files(["2026-12-22"], NOW.date(), path, lambda d: _csv(("005930", "삼성전자", 100, 5)))

    def down(day):
        raise OSError("연결 실패")
    assert exchange_files(["2026-12-21", "2026-12-22"], NOW.date(), path, down) == {"2026-12-22": {"005930": [100, 95]}}
    (tmp_path / "bad.gz").write_bytes(b"not gzip")
    assert exchange_files(["2026-12-22"], NOW.date(), str(tmp_path / "bad.gz"), down) == {}


def test_foreign_closes_skip_open_day_and_futures():
    from hublib.charts import foreign_closes
    bars = [("2026-12-21", 134.761), ("2026-12-22", 135.0), ("2026-12-23", 136.0)]
    got = foreign_closes({"엔비디아": "NVDA", "원유/유가": "CL=F"}, since="2026-12-01", now=NOW, quotes={}, bars_of=lambda t, since: bars)
    assert got == {"엔비디아": {"d": ["2026-12-21", "2026-12-22"], "v": [134.76, 135.0], "c": "$"}}


def test_listed_codes_use_hub_names():
    from hublib.quotes import listed_codes
    rows = [{"name": "NAVER", "code": "035420"}, {"name": "현대차", "code": "005380"}]
    assert listed_codes(rows, _book()) == {"네이버": "035420", "현대차": "005380"}


def test_with_charts_adds_series_without_touching_input():
    from hublib.board import with_charts
    board = {"stocks": {"a": {"삼성전자": {"rows": []}}, "b": {"무명": {"rows": []}}}, "quiz": []}
    out = with_charts(board, {"삼성전자": {"d": ["2026-12-22"], "v": [1]}})
    assert out["stocks"]["a"]["삼성전자"]["px"] == {"d": ["2026-12-22"], "v": [1]} and "px" not in out["stocks"]["b"]["무명"]
    assert "px" not in board["stocks"]["a"]["삼성전자"]


def test_dead_source_is_given_up_early():
    """응답 없는 서버를 600종목마다 기다리면 빌드 제한 시간(20분)을 넘겨 그날 배포가 통째로 끊긴다."""
    from hublib.charts import GIVE_UP, WORKERS, exchange_files, korean_closes
    asked = []

    def dead(key):
        asked.append(key)
        raise OSError("응답 없음")
    codes = {f"종목{i}": str(i) for i in range(600)}
    assert korean_closes(codes, since="2026-12-01", now=NOW, asof=SETTLED, bars_of=dead, files_of=lambda d: {}) == {}
    assert len(asked) < GIVE_UP + WORKERS * 2
    asked.clear()
    assert exchange_files([f"2026-{m:02d}-01" for m in range(1, 13)] * 20, NOW.date(), "/nonexistent/none.gz", dead) == {}
    assert len(asked) < GIVE_UP + WORKERS * 2


def _days(n, first=1):
    return [f"2026-12-{d:02d}" for d in range(first, first + n)]


def test_after_hours_swings_two_days_in_a_row_use_the_official_close():
    """한미반도체 11-24·11-25 — 이틀 내리 야간 거래가 크게 움직여도 두 파일이 같은 값을 말하면 그 값이 공식 종가다."""
    days, close = _days(8), [100, 101, 102, 110, 99, 100, 101, 102]
    files = {d: {"005930": [c, p]} for d, c, p in zip(days, close, [99, *close])}
    bars = [(d, c * k) for d, c, k in zip(days, close, [1, 1, 1, .95, .8, 1, 1, 1])]
    assert _kr(bars, files)["삼성전자"]["v"] == close


def test_near_limit_move_in_after_hours_is_not_a_close():
    """펩트론 10-07 — 야간에 25.8% 빠졌지만 공식 종가는 130,600원이다."""
    days, close = _days(8), [130, 131, 130, 130.6, 131, 132, 131, 130]
    files = {d: {"005930": [c, p]} for d, c, p in zip(days, close, [129, *close])}
    bars = [(d, 96.9 if i == 3 else c) for i, (d, c) in enumerate(zip(days, close))]
    assert _kr(bars, files)["삼성전자"]["v"] == close


def test_next_day_base_price_wins_when_the_file_was_made_early():
    """에이스토리 11-18 — 그날 파일(2,090원)은 마감 전에 만들어졌고, 다음 날 파일의 전일 종가(2,100원)가 맞다."""
    days = _days(8)
    files = {d: {"005930": [2100, 2100]} for d in days} | {days[3]: {"005930": [2090, 2100]}}
    bars = [(d, 2740 if i == 3 else 2100) for i, d in enumerate(days)]
    assert _kr(bars, files)["삼성전자"]["v"] == [2100] * 8


def test_slow_source_stops_before_the_job_limit(monkeypatch):
    """종목마다 15초씩 걸려 응답하면 실패가 쌓이지 않아도 20분을 넘긴다."""
    from hublib import charts
    clock = iter(range(0, 100000, 40))
    monkeypatch.setattr(charts, "_clock", lambda: next(clock))
    asked = []
    got = charts._each({str(i): i for i in range(600)}, lambda i: asked.append(i) or i, "일봉")
    assert len(asked) < 50 and len(got) == len(asked)


def test_foreign_chart_reaches_the_quote_above_it():
    """야후는 자정이 지나면 마지막 일봉을 비운다 — 시세표는 12-22 종가인데 그래프가 12-21 에서 끝나면 안 된다."""
    from hublib.charts import foreign_closes
    bars = [("2026-12-18", 9100.0), ("2026-12-21", 9296.0)]
    ends = lambda quote: foreign_closes({"키옥시아": "285A.T"}, since="2026-12-01", now=NOW, quotes={"키옥시아": quote}, bars_of=lambda t, since: bars)["키옥시아"]
    assert (ends([9150.0, -1.57, "2026-12-22", "¥", False])["d"][-1], ends([9150.0, -1.57, "2026-12-22", "¥", False])["v"][-1]) == ("2026-12-22", 9150.0)
    assert ends([9150.0, -1.57, "2026-12-22", "¥", True])["d"][-1] == "2026-12-21", "장중 값은 종가가 아니다"
    assert ends([9296.0, 1.0, "2026-12-21", "¥", False])["d"] == ["2026-12-18", "2026-12-21"]


def test_first_day_of_a_new_listing_uses_the_official_close():
    """글로벌테크놀로지 09-29 상장 — 첫 주는 야간 거래가 크게 벌어진다. 공식 종가 18,220원 대신 14,500원이 나오면 다음 날이 +31.7% 로 보인다."""
    days, close = _days(14), [18220, 19100, 16730, 15350, 14700, 12720, 11340, 10350, 9380, 9300, 9250, 9200, 9150, 9100]
    night = [14500, 18230, 16250, 14860, 14540, 12420, 11120, 10500, 9310, 9290, 9240, 9190, 9140, 9100]
    files = {d: {"005930": [c, p]} for d, c, p in zip(days, close, [10000, *close])}
    assert _kr(list(zip(days, night)), files)["삼성전자"]["v"] == close
