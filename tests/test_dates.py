# -*- coding: utf-8 -*-
"""집계 대상과 날짜 비교 — 견본 리포트가 섞이거나 위클리 id('2026-W27')가 날짜보다 크게 비교되던 버그의 회귀 방지."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _touch(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("<html></html>", encoding="utf-8")


def test_discover_skips_fixtures_outputs_and_hidden_dirs(tmp_path):
    from hublib.parse import discover
    _touch(tmp_path / "reports/daily/2026-12-21.html")
    for bad in ("tests/fixtures/reports/daily/2026-05-04.html", "_site/reports/daily/2026-12-21.html",
                "build/2026-12-20.html", ".claude/worktrees/x/reports/daily/2026-12-19.html",
                "node_modules/a/2026-12-18.html"):
        _touch(tmp_path / bad)
    got = [os.path.relpath(p, tmp_path) for p in discover(str(tmp_path))]
    assert got == [os.path.join("reports", "daily", "2026-12-21.html")]


def test_discover_works_when_root_itself_is_inside_hidden_dir(tmp_path):
    """워크트리(.claude/worktrees/…)나 tests 폴더 안에서 빌드해도 그 안의 리포트는 찾아야 한다."""
    from hublib.parse import discover
    root = tmp_path / ".claude/worktrees/tests"
    _touch(root / "reports/daily/2026-12-21.html")
    assert len(discover(str(root))) == 1


def _report(rid, sort_date, rtype, **kw):
    base = {"type": rtype, "id": rid, "sort_date": sort_date, "headline": "", "subhead": "", "quote": {},
            "insights": [], "timeline": [], "actions": [], "glossary": [], "indicators": [], "next": [],
            "readings": [], "strategy": [], "sectors": []}
    if rtype == "daily":
        base["date"] = rid
    return {**base, **kw}


def test_principle_last_seen_and_glossary_order_use_real_dates():
    from hublib.aggregate import aggregate
    act = [{"kind": "do", "text": "분할매수로 적립하기"}]
    weekly = _report("2026-W27", "2026-07-03", "weekly", actions=act,
                     glossary=[{"title": "옛 용어", "tag": "", "body": "b"}])
    daily = _report("2026-12-21", "2026-12-21", "daily", actions=act,
                    glossary=[{"title": "새 용어", "tag": "", "body": "b"}])
    agg = aggregate([weekly, daily])
    p = next(p for p in agg["principles"] if p["principle"].startswith("분할매수"))
    assert p["last_seen"] == "2026-12-21"
    assert [g["term"] for g in agg["glossary"]] == ["새 용어", "옛 용어"]


def test_whatsnew_last_mention_ignores_weekly_label_order():
    from hublib.whatsnew import summarize
    data = {"build": {"to": "2026-12-21"}, "stocks": [{"name": "삼성전자", "count": 2, "mentions": [
        {"date": "2026-W27", "sort_date": "2026-07-03"}, {"date": "2026-12-21", "sort_date": "2026-12-21"}]}]}
    assert summarize(data)["stocks"]["삼성전자"]["last"] == "2026-12-21"
