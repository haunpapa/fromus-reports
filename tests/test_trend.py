# -*- coding: utf-8 -*-
"""흐름 화면 자료 (hublib.trend) — 섹터 이야기의 변화, 지수, 대표님 원칙과 관점."""
import copy
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["삼성전자", "SK하이닉스", "현대차"], fallback=False)


def _daily(d, *cards, **kw):
    return {"type": "daily", "id": d, "sort_date": d, "indicators": [],
            "sectors": [{"name": n, "sub": "", "stocks": s, "note": note} for n, s, note in cards], **kw}


CHIP = ("반도체 · 전자부품", ["삼성전자 +4.21%", "SK하이닉스 +1.80%"], "HBM 이야기")
CARS = ("자동차", ["현대차 +15.23%"], "로봇 기대")
BUYS = ("코스피 기관 순매수 TOP", ["삼성전자", "현대차"], "")
WEAK = ("약세 종목", ["현대차 −3%"], "")
AGG = {"series": {}, "principles": [], "stance": []}
KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime(2026, 12, 23, 7, 30, tzinfo=KST)


def _trend(reports, **agg):
    from hublib.trend import build_trend
    return build_trend(reports, {**AGG, **agg}, _book(), NOW)


def _sector(t, name):
    return next(s for s in t["sectors"] if s["t"] == name)


def test_sector_counts_reports_not_cards():
    t = _trend([_daily("2026-11-30", CHIP), _daily("2026-12-21", CHIP, CHIP), _daily("2026-12-22", CARS, BUYS, WEAK)])
    assert t["months"] == [["2026-11", 1], ["2026-12", 2]]
    chip = _sector(t, "반도체·메모리")
    assert chip["by"] == [1, 1] and chip["now"] == 2 and chip["last"] == "2026-12-21"
    assert {s["t"] for s in t["sectors"]} == {"반도체·메모리", "전자부품·기판", "자동차·현대차그룹"}, "수급·시황 카드는 섹터가 아니다"


def test_sectors_are_ordered_by_recent_share_and_compare_with_before():
    from hublib.trend import WINDOW
    days = [f"2026-{m:02d}-{d:02d}" for m in (9, 10) for d in range(1, 29)]
    old, new = days[:-WINDOW], days[-WINDOW:]
    t = _trend([*[_daily(d, CHIP) for d in old], *[_daily(d, CARS) for d in new]])
    assert [(s["t"], s["now"], s["was"]) for s in t["sectors"]] == [("자동차·현대차그룹", WINDOW, 0), ("반도체·메모리", 0, WINDOW), ("전자부품·기판", 0, WINDOW)]
    assert t["window"] == WINDOW


def test_sector_cards_carry_stocks_with_change_and_source():
    card = _sector(_trend([_daily("2026-12-22", CHIP)]), "반도체·메모리")["cards"][0]
    assert card == {"d": "2026-12-22", "id": "2026-12-22", "n": "반도체 · 전자부품", "x": "HBM 이야기", "s": [["삼성전자", 4.21], ["SK하이닉스", 1.8]]}


def test_weekly_reports_do_not_change_the_share():
    t = _trend([_daily("2026-12-22", CHIP), {**_daily("2026-12-20", CHIP), "type": "weekly"}])
    assert t["months"] == [["2026-12", 1]] and _sector(t, "반도체·메모리")["by"] == [1]


@pytest.mark.parametrize("name,theme", [
    ("MLCC · 기판", "전자부품·기판"), ("AI 부품 · MLCC", "전자부품·기판"), ("CCL 밸류체인", "전자부품·기판"), ("보안 · 인증", "보안"), ("AI 부정행위 방지 · 보안 카메라", "보안"),
    ("AI 데이터센터 규제 우려", "AI 인프라·빅테크"), ("M7 빅테크", "AI 인프라·빅테크"), ("건설 / 철강", "건설·철강"), ("강관·철강 · 공모주", "건설·철강"),
    ("정유·에너지", "에너지·화학"), ("리튬", "2차전지"), ("HLB 그룹 하한가", "바이오·제약"), ("오가노이드 · 의료 AI", "바이오·제약"), ("인터넷 플랫폼", "소프트웨어·AI"),
    ("실적과 주주환원", "주주환원·가치주"), ("면세 · 개별 재료", "소비·유통"), ("희토류", "원자재·안전자산"),
    ("반도체 · 부품", "반도체·메모리"), ("로봇 부품", "로봇·피지컬AI"),
])
def test_titles_that_had_no_sector(name, theme):
    from hublib.parse import sector_theme
    assert sector_theme(name) == theme


def test_title_only_words_do_not_scan_card_text():
    """'엔비디아'·'부품' 은 본문에 너무 자주 나온다. 간접 언급 집계(THEME_KEYS)에 넣으면 섹터 순위가 뒤집힌다."""
    from hublib.config import THEME_KEYS
    assert "AI 인프라·빅테크" not in THEME_KEYS and "전자부품·기판" not in THEME_KEYS


def test_index_line_reaches_the_latest_report():
    """야후 지수는 하루 늦을 때가 있다 — 오늘 화면의 코스피와 어긋나지 않게 리포트 값으로 잇는다."""
    series = {"코스피": [{"date": "2026-12-18", "value": 5150.48}, {"date": "2026-12-21", "value": 5290.34}],
              "나스닥": [{"date": "2026-12-21", "value": 24600.0}, {"date": "2026-12-22", "value": 24646.76}], "WTI 유가": [{"date": "2026-12-14", "value": 77.2}]}
    r = _daily("2026-12-22", indicators=[{"label": "KOSPI · 코스피", "value": "5,173.41", "change": "▼ 116.93p (−2.21%)"}])
    got = {i["n"]: i for i in _trend([r], series=series)["indices"]}
    assert got["코스피"]["d"][-1] == "2026-12-22" and got["코스피"]["v"] == [5150.48, 5290.34, 5173.41]
    assert set(got) == {"코스피", "나스닥"}


def test_index_line_leaves_out_a_session_still_open():
    """새벽 3시 빌드에서 나스닥은 아직 장중이고, 낮 빌드에서는 코스피가 장중이다."""
    from hublib.trend import build_trend
    series = {n: [{"date": d, "value": 1.0} for d in ("2026-12-18", "2026-12-21", "2026-12-22")] for n in ("코스피", "나스닥")}
    last = lambda now: {i["n"]: i["d"][-1] for i in build_trend([], {**AGG, "series": series}, _book(), now)["indices"]}
    assert last(NOW.replace(hour=3)) == {"코스피": "2026-12-22", "나스닥": "2026-12-21"}
    assert last(NOW.replace(day=22, hour=11)) == {"코스피": "2026-12-21", "나스닥": "2026-12-21"}


def _principle(*occ, by="이혜나 대표님"):
    rows = [{"id": d, "sort_date": d, "source": s, "text": x, "by": by} for d, s, x in occ]
    t = _trend([_daily("2026-12-22")], principles=[{"principle": "분할매수·적립 — 타이밍 대신 기계적 매수", "count": len(rows), "occurrences": rows}])
    return [s["x"] for s in t["principles"][0]["say"]]


def test_principle_quotes_must_show_the_word():
    """원문이 200자에서 잘려 정작 원칙 낱말이 안 보이는 발언은 근거로 보여 줄 수 없다."""
    assert _principle(("2026-12-21", "핵심메시지", "지금은 그냥 쉬어 갈 때구나"), ("2026-12-18", "대표님", "적립은 계속합니다")) == ["적립은 계속합니다"]


def test_principle_quotes_are_one_a_day_and_prefer_own_words():
    got = _principle(("2026-12-21", "핵심메시지", "13일(일) 22:05~22:15 · 적립 이야기를 다시 했어요"), ("2026-12-21", "대표님", "적립하고 기다립시다"), ("2026-12-18", "핵심메시지", "13일(일) 22:05~22:15 · 적립 화면"))
    assert got == ["적립하고 기다립시다", "적립 화면"]


def test_cut_principle_quote_ends_with_a_mark():
    text = ("적립 " + "가나다라 " * 60)[:200]
    assert _principle(("2026-12-21", "대표님", text))[0].endswith("가나다라…")


def test_principles_show_what_the_leader_said():
    occ = [{"id": "2026-12-18", "sort_date": "2026-12-18", "source": "핵심메시지", "by": "이혜나 대표님", "text": "18일 17:56~18:13 · \"열심히 모아앗\" — 적립 화면을 올렸어요"},
           {"id": "2026-12-21", "sort_date": "2026-12-21", "source": "대표님", "by": "ㄱ 이혜나 대표", "text": "쌀 때 열심히 적립하고 기다리자"},
           {"id": "2026-12-22", "sort_date": "2026-12-22", "source": "체크리스트", "text": "적립일 지키기"}]
    t = _trend([_daily("2026-12-22")], principles=[{"principle": "분할매수·적립 — 타이밍 대신 기계적 매수", "count": 3, "occurrences": occ}])
    p = t["principles"][0]
    assert (p["t"], p["x"], p["n"], p["by"]) == ("분할매수·적립", "타이밍 대신 기계적 매수", 3, [3])
    assert p["say"] == [{"d": "2026-12-21", "id": "2026-12-21", "x": "쌀 때 열심히 적립하고 기다리자"},
                        {"d": "2026-12-18", "id": "2026-12-18", "x": "\"열심히 모아앗\" — 적립 화면을 올렸어요"}], "할 일 문장은 대표님 말이 아니다"


def _said(name, quote, *titles, bullets=()):
    return {"name": name, "quote": quote, "key_messages": [{"title": t, "desc": ""} for t in titles], "bullets": [{"text": b} for b in bullets]}


def test_view_lists_every_point_and_marks_a_cut_one():
    """집계는 네 개만 남기고 80자에서 끊는다 — '핵심 4가지'라고 적으면 다섯 번째 말이 없는 셈이 된다."""
    five = _trend([_daily("2026-12-22", insights=[_said("이혜나 대표님", "기다리자", *"가나다라마")])])["views"][0]
    assert five["p"] == list("가나다라마")
    long = _trend([_daily("2026-12-22", insights=[_said("이혜나 대표님", "", bullets=["가나다라 " * 80])])])["views"][0]
    assert long["p"][0].endswith("가나다라…")


def test_views_are_newest_first_without_clock_marks():
    say = _said("이혜나 대표님", '"큰 그림을 보자"', '17:59~18:01 · "대기하셔도 좋을 거 같습니다"', "08:22 · 'AI'")
    v = _trend([_daily(d, headline=f"h{d}", insights=[say]) for d in ("2026-12-21", "2026-12-22")])["views"]
    assert [x["d"] for x in v] == ["2026-12-22", "2026-12-21"]
    assert v[0]["q"] == "큰 그림을 보자" and v[0]["p"] == ["\"대기하셔도 좋을 거 같습니다\"", "'AI'"]


def test_weekly_view_sits_on_its_real_date_and_other_speakers_are_left_out():
    """'2026-W27' 은 글자로 견주면 언제나 12월보다 뒤라서, 7월 관점이 맨 위에 올라온다."""
    v = _trend([_daily("2026-12-22", insights=[_said("탱이쌤", "저축"), _said("ㄱ 이혜나 대표", "기다리자")]), _daily("2026-12-21", insights=[_said("탱이쌤", "저축")]),
                {**_daily("2026-07-03", insights=[_said("이혜나 대표님", "천천히")]), "type": "weekly", "id": "2026-W27"}])["views"]
    assert [(x["id"], x["d"]) for x in v] == [("2026-12-22", "2026-12-22"), ("2026-W27", "2026-07-03")]


def test_input_is_not_changed_and_empty_is_fine():
    reports = [_daily("2026-12-22", CHIP)]
    before = copy.deepcopy(reports)
    _trend(reports)
    assert reports == before
    assert _trend([])["sectors"] == []


def test_loose_cash_words_are_not_evidence():
    """'증여하는 현금보다 … 현금은 다시 벌면 된다'는 현금 비중을 늘리라는 말이 아니다."""
    from hublib.trend import build_trend
    occ = [{"id": d, "sort_date": d, "source": "핵심메시지", "by": "이혜나 대표님", "text": x} for d, x in (("2026-11-18", "증여하는 현금보다 집의 가치가 큽니다. 현금은 다시 벌면 돼요"), ("2026-06-23", "본전 정리로 현금확보"))]
    t = build_trend([_daily("2026-12-22")], {**AGG, "principles": [{"principle": "현금은 총알 — 변동성 대비 현금 비중 확보", "count": 2, "occurrences": occ}]}, _book(), NOW)
    assert [s["d"] for s in t["principles"][0]["say"]] == ["2026-06-23"] and t["principles"][0]["n"] == 2


def test_card_naming_two_sectors_counts_for_both():
    """'자동차 · 로봇' 카드를 로봇으로만 세면 자동차 이야기가 끊긴 것처럼 보인다."""
    t = _trend([_daily("2026-12-22", ("자동차 · 로봇", ["현대차 +3%"], "합작"), ("코스닥 약세 · 카지노 급락", [], ""))])
    assert {s["t"]: (s["now"], s["cards"][0]["n"]) for s in t["sectors"]} == {
        "자동차·현대차그룹": (1, "자동차 · 로봇"), "로봇·피지컬AI": (1, "자동차 · 로봇"), "소비·유통": (1, "코스닥 약세 · 카지노 급락")}


@pytest.mark.parametrize("name,themes", [
    ("반도체 · 전자부품", ["반도체·메모리", "전자부품·기판"]), ("AI 부정행위 방지 · 보안 카메라", ["보안"]), ("로봇 부품", ["로봇·피지컬AI"]), ("MLCC / 기판", ["전자부품·기판"]),
    ("LG에너지솔루션 대규모 수주", ["2차전지"]), ("신규 상장 · 유통물량 주의", []), ("알테오젠 플랫폼 기술수출", []), ("오늘의 특징주", []),
])
def test_sector_themes_reads_each_part_of_the_title(name, themes):
    from hublib.stockbook import sector_themes
    assert sector_themes(name) == themes


def test_only_the_leaders_own_words_are_quoted():
    """집계의 '대표님' 표시는 발언 칸이라는 뜻이라 밝쌤·탱이쌤 말도 들어 있다. 주간전략은 리포트가 쓴 글이다."""
    assert _principle(("2026-12-21", "대표님", "적립은 계속합니다"), by="밝쌤") == []
    assert _principle(("2026-12-21", "주간전략", "적립은 계속합니다")) == []


def test_aggregate_keeps_who_said_it():
    from hublib.aggregate import aggregate
    from tests.test_mention_ranking import _report
    r = {**_report([]), "insights": [{**_said("밝쌤", "적립은 계속합니다"), "role": "", "body": ""}]}
    assert [o["by"] for p in aggregate([r])["principles"] for o in p["occurrences"]] == ["밝쌤"]


def test_long_history_keeps_the_last_year():
    from hublib.trend import MONTHS_KEEP
    days = [f"{y}-{m:02d}-10" for y in (2026, 2027) for m in range(1, 13)]
    t = _trend([_daily(d, CHIP) for d in days])
    assert len(t["months"]) == MONTHS_KEEP == 12 and t["months"][0][0] == "2027-01"
    assert _sector(t, "반도체·메모리")["by"] == [1] * 12


def test_sector_stocks_come_from_cards_about_that_sector_only():
    """'바이오 · 2차전지' 카드의 LG에너지솔루션이 바이오 종목으로 보이면 안 된다."""
    mixed, bio = ("바이오 · 반도체", ["SK하이닉스 +1%", "삼성전자 +1%"], ""), ("바이오", ["현대차 +1%"], "")
    t = _trend([_daily("2026-12-21", mixed, bio), _daily("2026-12-22", mixed, bio)])
    assert _sector(t, "바이오·제약")["stocks"] == [["현대차", 2]] and _sector(t, "바이오·제약")["now"] == 2
    assert _sector(t, "반도체·메모리")["stocks"] == []


def test_stock_sectors_prefer_cards_about_one_sector():
    from hublib.stockbook import _sectors
    card = lambda t: {"k": "card", "t": t}
    assert _sectors([card("바이오 · 2차전지"), card("바이오 · 2차전지"), card("2차전지")]) == ["2차전지"]
    assert _sectors([card("자동차 · 로봇")]) == ["자동차·현대차그룹", "로봇·피지컬AI"], "그런 카드가 없으면 함께 적힌 섹터를 모두 보여 준다"
