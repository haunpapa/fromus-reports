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


def test_quote_date_is_left_blank_when_index_is_unavailable():
    """지수를 못 받은 날 리포트 날짜로 대신 적으면, 장중 값이 어제 종가로 표시된다."""
    from hublib.collect import _last_trading_day
    assert _last_trading_day({"코스피": [{"date": "2026-12-21", "value": 1}]}) == "2026-12-21"
    assert _last_trading_day({}) == "" and _last_trading_day(None) == ""
