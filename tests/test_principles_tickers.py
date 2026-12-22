# -*- coding: utf-8 -*-
"""원칙 카운터 자기 인용 제외·강조/적용 이원 집계·last_seen 날짜 비교 + 오버뷰 티커 종목 수집 (2026-12-04)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


def _report(rid, actions=(), quotes=(), keymsgs=(), sectors=(), tickers=None, rtype="daily"):
    rec = {
        "type": rtype, "id": rid, "date": rid, "sort_date": rid if rtype == "daily" else "2026-07-03",
        "weekday": "", "headline": "", "subhead": "", "quote": {},
        "insights": [{"name": "이혜나", "quote": q, "key_messages": [], "bullets": []} for q in quotes]
                    + [{"name": "이혜나", "quote": "", "bullets": [],
                        "key_messages": [{"title": t, "desc": d} for t, d in keymsgs]}],
        "timeline": [], "actions": [{"kind": "do", "text": a} for a in actions], "glossary": [],
        "indicators": [], "next": [], "readings": [], "strategy": [],
        "sectors": [{"name": n, "sub": "", "note": "", "stocks": st} for n, st in sectors],
    }
    if tickers is not None:
        rec["overview_tickers"] = tickers
    return rec


def _prin(agg, head):
    return next(p for p in agg["principles"] if p["principle"].startswith(head))


def test_self_referential_counter_lines_are_not_counted():
    from hublib.aggregate import aggregate
    agg = aggregate([_report("2026-12-02", actions=[
        "음봉마다 분할매수로 모아 가기",
        "\"진작 살걸\" 금지 — '분할매수·적립'은 누적 238회 강조됐어요(KB 12/2 집계 기준)",
    ])])
    p = _prin(agg, "분할매수")
    assert p["count"] == 1
    assert all("누적" not in o["text"] for o in p["occurrences"])


def test_counter_clause_is_stripped_but_real_action_still_counts():
    from hublib.aggregate import aggregate
    agg = aggregate([_report("2026-12-02", actions=[
        "상한가 친 전선주 다음 날 아침 추격매수 금지 — 공부한 종목을 나눠 모으는 게 먼저예요. "
        "'추격매수 자제'는 누적 122회 강조됐어요(KB 12/1 집계 기준)",
        "사이드카 걸린 날의 강세주 따라 사기 금지 — '추격매수 자제'는 누적 120회 강조됐습니다(KB 11/27 집계 기준)",
    ])])
    p = _prin(agg, "추격매수")
    assert p["count"] == 1 and p["applied"] == 1          # 둘째 줄은 카운터 절에만 키워드가 있었다
    assert p["occurrences"][0]["text"].startswith("상한가 친 전선주")
    assert "누적" not in p["occurrences"][0]["text"]


def test_strip_self_ref_keeps_non_counter_clauses():
    from hublib.config import strip_self_ref
    t = "음봉 날만 분할매수 — 대표님 기준이에요. '분할매수·적립'은 누적 238회 강조됐어요(KB 12/2 집계 기준)"
    assert strip_self_ref(t) == "음봉 날만 분할매수 — 대표님 기준이에요."
    assert strip_self_ref("현금 비중 20% 유지") == "현금 비중 20% 유지"


def test_strip_self_ref_removes_the_whole_principle_name_with_a_dash():
    """원칙 이름 안의 줄표에서 문장을 자르면 앞 토막('분할매수·적립)이 남아 다시 세어진다 (2026-12-17 리포트)."""
    from hublib.aggregate import aggregate
    from hublib.config import strip_self_ref
    t = ("대장주는 볼린저밴드에서 멀어질 때부터 모아 가요. 지식허브 원칙 '분할매수·적립 — 타이밍 대신 기계적 매수'"
         "(강조 93회 · 체크리스트 적용 144회, KB 12/16 집계 기준)와 같은 말이에요.")
    assert strip_self_ref(t) == "대장주는 볼린저밴드에서 멀어질 때부터 모아 가요."
    assert not [p for p in aggregate([_report("2026-12-17", quotes=[t])])["principles"] if p["principle"].startswith("분할매수")]


def test_counter_sentence_without_the_source_note_is_also_removed():
    """'집계 기준'이 마침표 뒤에 따로 적히면 카운터 문장만 남는다 (2026-09-11 리포트)."""
    from hublib.config import strip_self_ref
    t = ("흐름을 기억해요. '순환매 대비 — 다음 차례 섹터 미리 준비' 원칙은 리포트 112건에서 23회 강조됐는데, "
         "오늘은 연도가 붙었습니다. KB 9/10 집계 기준")
    assert strip_self_ref(t) == "흐름을 기억해요."


def test_strip_self_ref_leaves_other_principle_names_intact():
    from hublib.config import strip_self_ref
    t = "'순환매 대비 — 다음 차례 섹터 미리 준비'를 기억해요. '추격매수 자제'는 누적 122회 강조됐어요"
    assert strip_self_ref(t) == "'순환매 대비 — 다음 차례 섹터 미리 준비'를 기억해요."


def test_emphasis_and_applied_are_split_by_source():
    from hublib.aggregate import aggregate
    agg = aggregate([_report("2026-12-03",
                             actions=["적립 계좌는 그대로 두기"],
                             quotes=["바닥은 몰라도 적립이 진리"],
                             keymsgs=[("분할 매수", "음봉마다 나눠서")])])
    p = _prin(agg, "분할매수")
    assert (p["emphasis"], p["applied"], p["count"]) == (2, 1, 3)


def test_last_seen_compares_dates_not_strings():
    from hublib.aggregate import aggregate
    agg = aggregate([
        _report("2026-W27", rtype="weekly", actions=["분할매수 원칙 유지"]),
        _report("2026-12-03", actions=["적립은 계속"]),
    ])
    assert _prin(agg, "분할매수")["last_seen"] == "2026-12-03"   # 문자열 비교면 '2026-W27'


def test_ticker_classifier_skips_indices_rates_fx():
    from hublib.config import is_ticker_stock
    for name in ("KOSPI", "KOSDAQ150 선물", "USD/KRW", "국고채 3년", "US 10Y", "회사채 AA−",
                 "필라델피아 반도체", "닛케이225", "대만 가권", "WTI", "비트코인", "KOSPI 장중 고가", "거래대금",
                 "원·달러", "원/100엔", "엔/달러", "엔·달러", "위안/달러", "상하이종합", "프로그램 차익", "프로그램 비차익"):
        assert not is_ticker_stock(name), name
    for name in ("엔비디아", "AMD", "SK하이닉스", "KODEX 반도체레버리지", "KT&G", "S-Oil", "원익IPS", "달러트리",
                 "다우기술", "다우데이타", "경동도시가스", "컴퍼니케이", "KODEX 코스닥150", "TIGER 미국S&P500"):
        assert is_ticker_stock(name), name


def test_ticker_mentions_add_stocks_without_double_counting():
    from hublib.aggregate import aggregate
    tickers = [
        {"name": "KOSPI", "label": "KOSPI", "value": "5,518.27", "change": "+3.17%"},
        {"name": "엔비디아", "label": "엔비디아(2일)", "value": "", "change": "−3.16%"},
        {"name": "SK하이닉스", "label": "SK하이닉스", "value": "1,337,000", "change": "+3.56%"},
    ]
    agg = aggregate([_report("2026-12-03", sectors=[("반도체 · 부품", ["SK하이닉스 +3.56%"])], tickers=tickers)])
    stocks = {s["name"]: s for s in agg["stocks"]}
    assert "KOSPI" not in stocks
    nv = stocks["엔비디아"]
    assert nv["count"] == 1 and nv["ticker_count"] == 1
    assert nv["mentions"][0]["source"] == "티커" and nv["mentions"][0]["annotation"] == "−3.16%"
    hx = stocks["SK하이닉스"]
    assert hx["count"] == 1 and hx["ticker_count"] == 0          # 섹터 칩으로 이미 집계된 리포트


def test_reports_without_tickers_key_still_aggregate():
    from hublib.aggregate import aggregate
    agg = aggregate([_report("2026-12-03", sectors=[("반도체 · 부품", ["삼성전자"])])])
    assert any(s["name"] == "삼성전자" for s in agg["stocks"])


def test_parse_reads_overview_tickers(tmp_path):
    from hublib.parse import parse_report
    html = """<html><head><title>프롬어스 Daily Report 2026.12.03</title></head><body>
    <details class="extra-market"><summary>전체 지표·종목 3개</summary><div class="extra-market-grid">
      <span class="ticker-item">KOSPI <b>5,518.27</b> <span class="tk-up">▲3.17%</span></span>
      <span class="ticker-item">엔비디아(2일) <span class="tk-dn">▼3.16%</span></span>
      <span class="ticker-item">거래대금(코스피) <b>17.9조원</b></span>
    </div></details></body></html>"""
    p = tmp_path / "2026-12-03.html"
    p.write_text(html, encoding="utf-8")
    t = parse_report(str(p))["overview_tickers"]
    assert [x["name"] for x in t] == ["KOSPI", "엔비디아", "거래대금"]
    assert t[0]["value"] == "5,518.27" and t[0]["change"] == "+3.17%"
    assert t[1]["label"] == "엔비디아(2일)" and t[1]["change"] == "−3.16%"
    assert t[2]["change"] == ""
