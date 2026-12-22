# -*- coding: utf-8 -*-
"""collect 단계의 실패 처리 — 하나가 잘못돼도 나머지는 배포하고, 추정해서 채우지 않는다 (hublib.collect)."""
import copy
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "reports", "daily", "2026-05-04.html")


def test_report_with_impossible_date_is_reported_not_fatal(tmp_path, monkeypatch):
    """제목 날짜 오타 하나로 그날 배포가 통째로 멈추면 안 된다."""
    from hublib import parse
    from hublib.collect import parse_reports
    monkeypatch.chdir(tmp_path)
    good, bad = tmp_path / "2026-05-04.html", tmp_path / "2026-05-05.html"
    shutil.copy(FIXTURE, good)
    bad.write_text(open(FIXTURE, encoding="utf-8").read() + "<!-- 다른 파일 -->", encoding="utf-8")
    real = parse.parse_report
    monkeypatch.setattr(parse, "parse_report", lambda p: {**real(p), "sort_date": "9999-99-99"} if "05-05" in str(p) else real(p))
    reports, errors = parse_reports([str(good), str(bad)], str(tmp_path))
    assert [r["id"] for r in reports] == ["2026-05-04"] and errors == ["2026-05-05.html"]


def _data():
    return {"build": {"to": "2026-12-21"}, "stocks": [{"name": "삼성전자", "mentions": []}], "glossary": [{"term": "PER"}]}


CHAT = {"stocks": {"삼성전자": {"count": 3, "mentions": []}, "구글": {"count": 5, "mentions": []}}}


def test_merge_chat_does_not_touch_its_input():
    from hublib.collect import merge_chat
    data = _data()
    before = copy.deepcopy(data)
    merged = merge_chat(data, CHAT)
    assert data == before and [s["name"] for s in merged["stocks"]] == ["삼성전자", "구글"]


def test_merge_failure_returns_the_unmerged_data(monkeypatch):
    import merge_hub
    from hublib.collect import merge_chat

    def broken(chat):
        raise ValueError("연결망 계산 실패")
    monkeypatch.setattr(merge_hub, "_co_edges", broken)                        # 종목을 이미 합친 뒤에 실패하는 지점
    out = merge_chat(_data(), CHAT)
    assert out["build"]["chat_merge_error"] and {k: v for k, v in out.items() if k != "build"} == {k: v for k, v in _data().items() if k != "build"}


def test_quotes_are_skipped_without_network(monkeypatch):
    from hublib.collect import fetch_quotes
    from hublib.stocknames import NameBook
    monkeypatch.setenv("QUOTES_SKIP", "1")
    q = fetch_quotes({"date": "2026-12-22", "rows": [{"name": "현대차", "close": 1.0, "change_1d": 1.0}]}, None, NameBook(["현대차"], fallback=False))
    assert q["kr"] == {} and q["etf"] == {} and q["asof"]["date"] == ""


def test_quotes_carry_the_snapshot_date_and_state(monkeypatch):
    """지수의 마지막 날짜가 아니라 시세 파일 자신의 날짜를 쓴다"""
    from hublib import collect, krx, quotes
    from hublib.stocknames import NameBook
    monkeypatch.delenv("QUOTES_SKIP", raising=False)
    monkeypatch.setattr(krx, "is_settled", lambda *_a: True)
    monkeypatch.setattr(quotes, "fetch_etfs", lambda _now: quotes.EMPTY)
    monkeypatch.setattr(quotes, "fetch_foreign", lambda _t, _now: {})
    snap = {"date": "2026-12-22", "rows": [{"name": "현대차", "close": 316000.0, "change_1d": 0.64}]}
    q = collect.fetch_quotes(snap, None, NameBook(["현대차"], fallback=False))
    assert q["asof"] == {"date": "2026-12-22", "intraday": False} and q["kr"] == {"현대차": [316000, 0.64]}


def test_stock_records_survive_chart_failure(monkeypatch):
    from hublib import charts, collect
    from hublib.stocknames import NameBook

    def broken(*_a):
        raise OSError("원본 응답 없음")
    monkeypatch.setattr(charts, "fetch_charts", broken)
    board = {"today": {"stocks": [{"n": "현대차"}]}, "quotes": {"asof": {"date": "", "intraday": None}}, "stocks": {"a": {"현대차": {"rows": [1]}}}}
    assert collect.add_charts(board, {"rows": []}, None, NameBook(["현대차"], fallback=False), "2026-04-01", None) == board


def test_charts_are_skipped_without_network(monkeypatch):
    from hublib.charts import fetch_charts
    monkeypatch.setenv("QUOTES_SKIP", "1")
    assert fetch_charts(["현대차"], {"rows": [{"name": "현대차", "code": "005380"}]}, {"date": "", "intraday": None}, None, None, "2026-04-01", None) == {}


def test_trend_failure_leaves_the_other_screens(monkeypatch, capsys):
    """흐름 자료 하나 때문에 오늘 화면까지 배포가 끊기면 안 된다. 빈 자료는 끊김 검사가 알린다."""
    from hublib import trend
    from hublib.collect import make_trend

    def broken(*a):
        raise ValueError("형식이 바뀜")
    monkeypatch.setattr(trend, "build_trend", broken)
    got = make_trend([], {}, None, None)
    assert got == {"window": 0, "months": [], "asof": "", "sectors": [], "indices": [], "principles": [], "views": []}
    assert "형식이 바뀜" in capsys.readouterr().err
