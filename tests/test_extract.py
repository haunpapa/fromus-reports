# -*- coding: utf-8 -*-
"""리포트 원문에서 수급·퀴즈·종목 등락 추출 (hublib.extract). 마크업은 실제 데일리 리포트에서 옮겨 왔다."""
import os
import sys

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _soup(html):
    return BeautifulSoup(html, "lxml")


def _row(name, val):
    return f'<div class="flow-row"><div class="flow-name">{name}</div><div class="flow-val">{val}</div></div>'


def _flow(unit, body):
    return _soup('<div class="flow"><div class="flow-h"><span>◀ 순매도</span>'
                 f'<span>{unit}</span><span>순매수 ▶</span></div>{body}</div>')


def _amt(flow, market, who):
    return next((r["amt"] for r in flow["rows"] if r["market"] == market and r["who"] == who), None)


def test_flow_in_eok():
    from hublib.extract import parse_flow
    f = parse_flow(_flow("단위: 억원 · 철이Bot 15:42 잠정",
                         '<div class="flow-group">KOSPI</div>' + _row("외국인", "−4,210") + _row("기관", "+13,000")
                         + '<div class="flow-group">KOSDAQ</div>' + _row("외국인", "−1,025")))
    assert _amt(f, "KOSPI", "외국인") == -4210
    assert _amt(f, "KOSPI", "기관") == 13000
    assert _amt(f, "KOSDAQ", "외국인") == -1025
    assert f["source"] == "철이Bot 15:42 잠정"


def test_flow_in_jo_is_converted_to_eok():
    from hublib.extract import parse_flow
    f = parse_flow(_flow("단위: 조원 · 두 시장 동일 눈금 · KRX Brief 15:45",
                         '<div class="flow-group">KOSPI</div>' + _row("외국인", "−1.53")))
    assert _amt(f, "KOSPI", "외국인") == -15300
    assert f["source"] == "KRX Brief 15:45"


def test_flow_mixed_units_explicit_suffix_wins():
    """'조원(코스닥은 억원)' 날의 −1,469억이 1,469조로 읽히면 안 된다."""
    from hublib.extract import parse_flow
    f = parse_flow(_flow("단위: 조원(코스닥은 억원) · KRX Brief 15:45",
                         '<div class="flow-group">KOSPI</div>' + _row("외국인", "+0.40")
                         + '<div class="flow-group">KOSDAQ</div>' + _row("외국인", "−1,469억") + _row("기관", "+2,148")))
    assert _amt(f, "KOSPI", "외국인") == 4000
    assert _amt(f, "KOSDAQ", "외국인") == -1469
    assert _amt(f, "KOSDAQ", "기관") == 2148


def test_flow_group_variants_and_unknown_groups():
    from hublib.extract import parse_flow
    f = parse_flow(_flow("단위: 억원",
                         '<div class="flow-group">KOSPI 현물</div>' + _row("외국인", "−6,404")
                         + '<div class="flow-group">KOSPI200 선물</div>' + _row("외국인", "+3,608")
                         + '<div class="flow-group">KOSPI 기관 안쪽</div>' + _row("연기금", "+2,686")))
    assert _amt(f, "KOSPI", "외국인") == -6404
    assert _amt(f, "KOSPI200 선물", "외국인") == 3608
    assert all(r["who"] != "연기금" for r in f["rows"]), "현물 3주체와 섞이면 합계가 틀어진다"


def test_flow_without_group_falls_back_to_header_market():
    from hublib.extract import parse_flow
    html = ('<div class="flow"><div class="flow-h">코스피 투자주체별 순매수</div><div class="flow-group">'
            + _row("외국인", "−4,272억") + _row("개인", "−2조2,875억") + "</div></div>")
    f = parse_flow(_soup(html))
    assert _amt(f, "KOSPI", "외국인") == -4272
    assert _amt(f, "KOSPI", "개인") == -22875


@pytest.mark.parametrize("html", ["<p>없음</p>", '<div class="flow"><div class="flow-h">단위: 억원</div></div>'])
def test_flow_absent_returns_none(html):
    from hublib.extract import parse_flow
    assert parse_flow(_soup(html)) is None


def test_quiz_answer_from_data_ok_and_explanation():
    from hublib.extract import parse_quiz
    q = parse_quiz(_soup(
        '<div class="quiz"><div class="quiz-kicker">Q1 · 받아 낸 손 (섹션 04)</div><div class="quiz-q">구조는?</div>'
        '<button class="quiz-opt">① 가</button><button class="quiz-opt" data-ok="1">② 나</button>'
        '<button class="quiz-opt">③ 다</button><div class="quiz-exp">정답은 ②. 이유.</div></div>'))
    assert q == [{"topic": "받아 낸 손", "q": "구조는?", "choices": ["가", "나", "다"], "answer": 1, "exp": "이유."}]


def test_quiz_without_data_ok_uses_circled_number():
    from hublib.extract import parse_quiz
    q = parse_quiz(_soup('<div class="quiz"><div class="quiz-q">질문</div><button class="quiz-opt">① 가</button>'
                         '<button class="quiz-opt">② 나</button><div class="quiz-exp">정답: ① — 설명</div></div>'))
    assert q[0]["answer"] == 0 and q[0]["exp"] == "설명"


def test_quiz_without_known_answer_is_dropped():
    from hublib.extract import parse_quiz
    assert parse_quiz(_soup('<div class="quiz"><div class="quiz-q">질문</div><button class="quiz-opt">① 가</button>'
                            '<button class="quiz-opt">② 나</button><div class="quiz-exp">설명만</div></div>')) == []


def test_tickers_stock_changes_only_and_deduped():
    from hublib.extract import parse_tickers
    item = '<span class="ticker-item">{}</span>'
    html = "".join(item.format(x) for x in (
        "KOSPI <b>5,290.34</b> <span>▲2.72%</span>", "삼성전자 <span>▲4.21%</span>",
        "테슬라(18일) <span>▲4.60%</span>", "마이크론(18일) <span>▼6.2%</span>",
        "거래대금(코스피) <b>14.5조원</b>", "삼성전자 <span>▲4.21%</span>"))
    assert parse_tickers(_soup(html)) == [
        {"name": "삼성전자", "pct": 4.21, "asof": ""},
        {"name": "테슬라", "pct": 4.6, "asof": "18일"},
        {"name": "마이크론", "pct": -6.2, "asof": "18일"}]


def test_parse_report_carries_new_fields_on_old_reports():
    from hublib.parse import parse_report
    r = parse_report(os.path.join(os.path.dirname(__file__), "fixtures", "reports", "daily", "2026-05-04.html"))
    assert r["flow"] is None and r["quiz"] == [] and isinstance(r["tickers"], list)


def test_cache_is_invalidated_when_any_parser_module_changes(tmp_path):
    from hublib import cache
    a, b = tmp_path / "parse.py", tmp_path / "extract.py"
    a.write_text("1"); b.write_text("1")
    before = cache.parser_stamp((str(a), str(b)))
    b.write_text("2")
    assert cache.parser_stamp((str(a), str(b))) != before
    assert {os.path.basename(p) for p in cache.PARSER_FILES} == {"parse.py", "extract.py"}


def test_headline_lines_follow_line_breaks():
    from hublib.extract import headline_lines
    el = _soup('<h1 class="cover-title">코스피 +2.72%로 5,290<br/>주말엔 "공지"가\n 왔고<br/><em>대표님은 "모으자"</em>고 했다<br/></h1>').h1
    assert headline_lines(el) == ["코스피 +2.72%로 5,290", '주말엔 "공지"가 왔고', '대표님은 "모으자"고 했다']
    assert el.find("br") is not None, "원본을 바꾸지 않는다"
    assert headline_lines(None) == []
