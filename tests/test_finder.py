# -*- coding: utf-8 -*-
"""찾기 색인 (hublib.finder) — 리포트·대표님 말·용어를 최신순 한 줄로."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _report(rid, sort_date=None, **kw):
    return {"type": "daily", "id": rid, "sort_date": sort_date or rid, "headline": "제목 " + rid, "subhead": "부제", "sectors": [],
            "insights": [], "timeline": [], "actions": [], "next": [], "readings": [], "glossary": [], **kw}


def _find(reports, chat=None):
    from hublib.finder import build_find
    return build_find(reports, chat or {})


def test_newest_first_across_kinds_and_weekly_real_date():
    items = _find([_report("2026-W27", "2026-07-03"), _report("2026-12-21")],
                  {"strategy": [{"date": "2026-12-20", "sharer": "ㄱ 이혜나", "desc": "200일선 아래에서는 꾸준하게 모아 보자고 말씀드려요"}]})
    assert [(i["d"], i["k"]) for i in items] == [("2026-12-21", "리포트"), ("2026-12-20", "대표님"), ("2026-07-03", "리포트")]


def test_leader_quotes_from_report_and_chat_are_one_kind():
    ins = {"name": "이혜나 대표님", "role": "", "quote": "쌀 때 적립하고 기다려요", "key_messages": [{"title": "16:54 · 정규반", "desc": "공지예요"}], "bullets": []}
    other = {"name": "밝쌤", "role": "", "quote": "코스닥은 홀수해", "key_messages": [], "bullets": []}
    items = _find([_report("2026-12-21", insights=[ins, other])])
    assert {i["t"] for i in items if i["k"] == "대표님"} == {"쌀 때 적립하고 기다려요", "16:54 · 정규반"}
    assert [i["by"] for i in items if i["t"] == "코스닥은 홀수해"] == ["밝쌤"]


def test_same_chat_message_indexed_once_with_longest_text():
    long = "꾸준한 적립보다 더 마음 편한 투자가 또 있을까요. 바닥을 맞추려 하지 말고 기다려요."
    chat = {"strategy": [{"date": "2026-12-21", "sharer": "ㄱ 이혜나", "desc": long[:40]}], "actions": [{"date": "2026-12-21", "sharer": "ㄱ 이혜나", "text": long}],
            "stocks": {"엔비디아": {"mentions": [{"date": "2026-12-21", "sharer": "ㄱ 이혜나", "type": "view", "snippet": long[:30], "full": long}]}}}
    items = _find([], chat)
    assert len(items) == 1 and items[0]["x"].endswith("기다려요.")


def test_short_chatter_and_other_people_are_left_out():
    chat = {"actions": [{"date": "2026-12-21", "sharer": "ㄱ 이혜나", "text": "이번주 적립완료입니다🥰"}, {"date": "2026-12-21", "sharer": "탱이", "text": "저도 오늘 적립을 마쳤어요 다들 수고 많으셨습니다 내일 봐요"}]}
    assert _find([], chat) == []


def test_glossary_term_keeps_latest_definition():
    g = lambda body: [{"title": "480일선 — 2년에 한 번", "tag": "🎓", "body": body}]
    items = [i for i in _find([_report("2026-08-01", glossary=g("옛 설명")), _report("2026-12-21", glossary=g("새 설명"))]) if i["k"] == "용어"]
    assert [(i["d"], i["x"]) for i in items] == [("2026-12-21", "새 설명")]


def test_text_is_trimmed_at_a_word():
    from hublib.finder import TEXT_MAX
    items = _find([_report("2026-12-21", timeline=[{"when": "", "title": "긴 글", "desc": "가나다라 " * 400, "tags": []}])])
    x = next(i["x"] for i in items if i["t"] == "긴 글")
    assert len(x) <= TEXT_MAX + 1 and x.endswith("…")


def test_split_by_age():
    from hublib.finder import split_find
    recent, old = split_find([{"d": "2026-12-21"}, {"d": "2026-10-01"}, {"d": "2026-05-01"}], "2026-12-21")
    assert [i["d"] for i in recent] == ["2026-12-21", "2026-10-01"] and [i["d"] for i in old] == ["2026-05-01"]
