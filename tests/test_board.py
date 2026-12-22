# -*- coding: utf-8 -*-
"""화면용 데이터 조립 (hublib.board) 과 끊김 검사 (hublib.health)."""
import copy
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODAY = datetime.date(2026, 12, 22)


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["현대차", "삼성전자"], fallback=False)


def _flow(kospi, kosdaq=-100):
    rows = [{"market": "KOSPI", "who": "외국인", "amt": kospi}, {"market": "KOSDAQ", "who": "외국인", "amt": kosdaq}]
    return {"source": "KRX Brief 15:45", "rows": rows}


def _daily(rid, flow=-4210, **kw):
    base = {"type": "daily", "id": rid, "date": rid, "sort_date": rid, "weekday": "월", "file": f"reports/daily/{rid}.html",
            "headline": "코스피 +2.72%로 5,290", "subhead": "부제", "quote": {}, "insights": [], "timeline": [], "readings": [], "glossary": [],
            "tickers": [], "sectors": [{"name": "자동차", "sub": "", "stocks": ["현대차 +15.23%"], "note": "급등"}],
            "indicators": [{"label": "KOSPI · 코스피", "value": "5,290.34", "change": "▲ 139.86p (+2.72%)", "explain": ""},
                           {"label": "원/달러 환율", "value": "1,332.4", "change": "▼ 5.7원 · 서울 15:30", "explain": ""},
                           {"label": "거래대금 · 코스피", "value": "14.2조원", "change": "", "explain": ""}],
            "actions": [{"kind": "do", "text": "적립일 지키기 — 거래일이 나흘뿐이에요"}, {"kind": "dont", "text": "따라 사기 금지"}],
            "next": [{"title": "12/23(수) 미 11월 PCE", "desc": "", "why": ""}],
            "quiz": [{"topic": "수급", "q": "질문", "choices": ["가", "나"], "answer": 1, "exp": "이유"}],
            "flow": _flow(flow) if flow is not None else None}
    return {**base, **kw}


DAYS = ("2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21")
QUOTES = {"asof": {"date": "2026-12-21", "intraday": False}, "kr": {"현대차": [300000, 15.2]}, "listed": 1,
          "etf_asof": {"date": "2026-12-21", "intraday": False}, "etf": {}, "us": {"애플": [342.0, 1.2, "2026-12-21", "$", False]}}


TREND = {"views": [{"d": "2026-12-21"}], "sectors": [{"last": "2026-12-21"}]}


def _board(reports=None, **kw):
    from hublib.board import build_board
    reports = reports if reports is not None else [_daily(d) for d in DAYS]
    return build_board(reports, kw.get("chat", {}), kw.get("quotes", QUOTES), _book(), {"generated": "2026-12-22 07:30", "to": "2026-12-21"})


def test_today_has_latest_report_and_split_actions():
    r = _board()["today"]["report"]
    assert (r["id"], r["file"]) == ("2026-12-21", "reports/daily/2026-12-21.html")
    assert r["actions"]["do"] == [{"t": "적립일 지키기", "why": "거래일이 나흘뿐이에요"}]
    assert r["actions"]["dont"] == [{"t": "따라 사기 금지", "why": ""}] and r["actions"]["watch"] == []


def test_action_text_drops_report_section_numbers():
    """'(섹션 04)' 는 리포트 안에서만 뜻이 있다."""
    acts = [{"kind": "watch", "text": "외국인 매도가 멈추는지 — 오늘은 4,210억원으로 커졌어요(섹션 04)"}]
    r = _board([_daily("2026-12-21", actions=acts)])["today"]["report"]
    assert r["actions"]["watch"] == [{"t": "외국인 매도가 멈추는지", "why": "오늘은 4,210억원으로 커졌어요"}]


def test_indices_keep_number_and_change():
    assert _board()["today"]["report"]["indices"] == [
        {"n": "코스피", "v": "5,290.34", "p": 2.72, "c": ""}, {"n": "원/달러", "v": "1,332.4", "p": None, "c": "▼ 5.7원"}]


def test_report_keeps_headline_lines():
    r = _board([_daily("2026-12-21", headline_lines=["첫 줄", "둘째 줄"])])["today"]["report"]
    assert r["lines"] == ["첫 줄", "둘째 줄"]


def test_aliases_point_to_stocks_that_exist():
    """화면은 별칭을 소문자·공백 제거로 찾는다. 기록에 없는 종목으로 보내지 않는다."""
    today = _board()["today"]
    assert today["aliases"]["현대자동차"] == "현대차"
    assert set(today["aliases"].values()) <= {s["n"] for s in today["stocks"]}
    assert all(k == k.lower().replace(" ", "") for k in today["aliases"])


def test_weekly_after_daily_does_not_replace_latest_daily():
    weekly = {**_daily("2026-W52"), "type": "weekly", "sort_date": "2026-12-25"}
    assert _board([_daily("2026-12-21"), weekly])["today"]["report"]["id"] == "2026-12-21"


def test_flow_streak_counts_back_to_the_first_opposite_day():
    from hublib.board import flow_streak
    days = [{"d": d, "KOSPI": {"외국인": a}} for d, a in zip(DAYS, (500, -1, -2, -3, -4))]
    assert flow_streak(days) == {"who": "외국인", "days": 4, "sum": -10, "since": "2026-12-16", "to": "2026-12-21"}


def test_flow_streak_stops_at_a_missing_day_and_zero():
    from hublib.board import flow_streak
    days = [{"d": d, "KOSPI": k} for d, k in zip(DAYS, ({"외국인": -9}, {}, {"외국인": -2}, {"외국인": -3}, {"외국인": -4}))]
    assert flow_streak(days)["days"] == 3, "표가 빈 날을 건너뛰고 세면 연속이라고 단정할 수 없다"
    assert flow_streak([{"d": "2026-12-21", "KOSPI": {"외국인": 0}}]) is None
    assert flow_streak([]) is None and flow_streak([{"d": "2026-12-21", "KOSPI": {}}]) is None


def test_flow_days_include_reports_without_table_as_gaps():
    f = _board([_daily("2026-12-18", flow=None), _daily("2026-12-21")])["today"]["flow"]
    assert [d["d"] for d in f["days"]] == ["2026-12-18", "2026-12-21"] and f["days"][0]["KOSPI"] == {}
    assert f["asof"] == "2026-12-21" and f["source"] == "KRX Brief 15:45"


def test_quiz_ids_are_stable_and_newest_first():
    quiz = _board()["quiz"]
    assert quiz[0]["id"] == "2026-12-21-1" and quiz[-1]["id"] == "2026-12-15-1"


def test_stock_shards_cover_every_indexed_stock():
    from hublib.stockbook import shard_of
    b = _board()
    for s in b["today"]["stocks"]:
        assert s["n"] in b["stocks"][shard_of(s["n"])]


def test_board_does_not_mutate_reports():
    reports = [_daily(d) for d in DAYS]
    before = copy.deepcopy(reports)
    _board(reports)
    assert reports == before


def test_empty_site_builds():
    b = _board([])
    assert b["today"]["report"] is None and b["today"]["stocks"] == [] and b["quiz"] == []


def _levels(board, today=TODAY, **build):
    from hublib.health import check
    return {p["key"]: p["level"] for p in check({"trend": TREND, **board}, {"to": "2026-12-21", **build}, today)}


def _charted(board):
    from hublib.board import with_charts
    return with_charts(board, {"현대차": {"d": ["2026-12-18", "2026-12-21"], "v": [260000, 300000]}})


def test_health_ok_only_warns_about_missing_ai():
    assert _levels(_charted(_board())) == {"ai": "warn"}
    assert _levels({**_charted(_board()), "ai_date": "2026-12-21"}) == {}


def test_health_warns_when_price_charts_are_missing():
    assert _levels(_board())["charts"] == "warn"


@pytest.mark.parametrize("trend,key,level", [
    ({"views": []}, "views", "warn"), ({"views": [{"d": "2026-12-18"}]}, "views", "warn"),
    ({"sectors": []}, "sectors", "fail"), ({"sectors": [{"last": "2026-12-01"}]}, "sectors", "fail")])
def test_health_notices_when_trend_stops(trend, key, level):
    """섹터 카드 제목 형식이 바뀌면 흐름 화면은 조용히 옛날 내용만 보여 주게 된다."""
    assert _levels({**_charted(_board()), "trend": {**TREND, **trend}})[key] == level


@pytest.mark.parametrize("change,key", [
    ({"flow": None}, "flow"), ({"actions": []}, "actions"), ({"quiz": []}, "quiz"), ({"next": []}, "agenda"), ({"next": []}, "next"), ({"sectors": []}, "stocks")])
def test_health_fails_when_a_feed_is_cut_for_days(change, key):
    reports = [_daily(d, **change) if key != "flow" else _daily(d, flow=None) for d in DAYS]
    if key == "stocks":
        reports = [_daily("2026-12-01"), *reports]
    assert _levels(_board(reports))[key] == "fail"


def test_health_single_missing_day_is_a_warning():
    reports = [_daily(d) for d in DAYS[:-1]] + [_daily(DAYS[-1], flow=None)]
    assert _levels(_board(reports))["flow"] == "warn"


def test_health_reports_parse_errors_and_stale_quotes():
    assert _levels(_board(), parse_errors=["reports/daily/x.html"])["parse"] == "fail"
    assert _levels(_board(quotes={**QUOTES, "kr": {}}))["quotes"] == "warn"
    old = {**QUOTES, "asof": {"date": "2026-12-17", "intraday": False}}
    assert _levels(_board(quotes=old))["quotes"] == "warn"


def test_health_fails_when_change_rates_are_unreadable():
    """2026-12: 원본의 항목 이름이 바뀌어 전 종목이 0.00% 로 나갔는데 빌드는 아무 말이 없었다"""
    many = {f"종목{i}": [1000, None] for i in range(9)}
    assert _levels(_board(quotes={**QUOTES, "kr": {**many, "현대차": [300000, 15.2]}, "listed": 10}))["quotes_pct"] == "fail"
    zeros = {n: [1000, 0] for n in many}
    assert _levels(_board(quotes={**QUOTES, "kr": zeros, "listed": 9}))["quotes_pct"] == "fail", "모두 0% 인 날도 읽지 못한 것이다"
    assert "quotes_pct" not in _levels(_board())


def test_health_warns_when_no_report_for_days():
    assert _levels(_board(), today=datetime.date(2026, 12, 29))["report"] == "warn"


def test_health_without_any_report_fails():
    assert _levels(_board([]))["report"] == "fail"


def test_health_markdown_lists_problems():
    from hublib.health import to_markdown
    md = to_markdown([{"level": "fail", "key": "flow", "msg": "수급이 끊겼습니다"}, {"level": "warn", "key": "ai", "msg": "AI 없음"}])
    assert "실패" in md and "수급이 끊겼습니다" in md and "AI 없음" in md
    assert "이상 없음" in to_markdown([])


def test_health_notices_cut_schedule_even_when_a_far_event_remains():
    """한 달 치 예고에 먼 일정 하나가 남아 있으면 '다가오는 일정이 있다'만으로는 끊김을 못 잡는다."""
    first = _daily(DAYS[0], next=[{"title": "1/27(수) FOMC", "desc": "", "why": ""}])
    levels = _levels(_board([first, *[_daily(d, next=[]) for d in DAYS[1:]]]))
    assert levels["next"] == "fail" and "agenda" not in levels


def test_health_warns_when_only_etf_quotes_arrived():
    """거래소 목록 조회만 실패하면 ETF 시세가 남아 표가 비지 않는다."""
    only_etf = {**QUOTES, "kr": {"KODEX 200": [70000, 1.0]}, "listed": 0}
    assert _levels(_board(quotes=only_etf))["quotes"] == "warn"
