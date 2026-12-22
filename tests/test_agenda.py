# -*- coding: utf-8 -*-
"""체크포인트 제목 → 날짜별 일정 (hublib.agenda). 제목은 전부 실제 12월 리포트에서 옮겨 왔다."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = datetime.date(2026, 12, 21)


def _p(title, base=BASE):
    from hublib.agenda import parse_title
    return [(e["date"] or e["month"], e["text"]) for e in parse_title(title, base)]


def test_single_date():
    assert _p("12/23(수) 미 11월 PCE·근원 PCE · 3분기 GDP 확정치") == [("2026-12-23", "미 11월 PCE·근원 PCE · 3분기 GDP 확정치")]


def test_arrow_chain_gives_each_date_its_own_text():
    assert _p("12/24(목) 미 조기 폐장 · 신규주택판매 → 12/25(금) 한·미 휴장") == [
        ("2026-12-24", "미 조기 폐장 · 신규주택판매"), ("2026-12-25", "한·미 휴장")]


def test_year_rollover_and_month_only():
    assert _p("2027년 1월 CES · 삼성전자 잔여 주주환원 확정 → 1/27(수) FOMC") == [
        ("2027-01", "CES · 삼성전자 잔여 주주환원 확정"), ("2027-01-27", "FOMC")]


def test_explicit_year_before_day_date():
    assert _p("12/30(수) FOMC 의사록 → 2027년 1/27(수) FOMC", datetime.date(2026, 12, 16)) == [
        ("2026-12-30", "FOMC 의사록"), ("2027-01-27", "FOMC")]


def test_date_inside_parentheses_is_not_an_event():
    got = _p("12/18(금) 밤 미시간대 소비자심리(확정) · 나스닥100 리밸런싱(12/21 앤트로픽 편입)", datetime.date(2026, 12, 18))
    assert got == [("2026-12-18", "밤 미시간대 소비자심리(확정) · 나스닥100 리밸런싱(12/21 앤트로픽 편입)")]


def test_same_day_continuation_after_arrow():
    got = _p("12/10(목) 04:00 FOMC 결과 → 같은 새벽 브로드컴 실적 → 22:30 미 11월 CPI → 12/15(화) 미 PPI", datetime.date(2026, 12, 7))
    assert got == [("2026-12-10", "04:00 FOMC 결과 · 같은 새벽 브로드컴 실적 · 22:30 미 11월 CPI"), ("2026-12-15", "미 PPI")]


def test_undated_tail_is_not_glued_to_previous_date():
    got = _p("증안펀드 첫 집행 → 12/11 코스피200 정기변경 적용 → 증안펀드 집행 여부", datetime.date(2026, 12, 2))
    assert got == [("2026-12-11", "코스피200 정기변경 적용")]


def test_trailing_month_only_segment():
    got = _p("12/30(수) FOMC 의사록 → 1월 말 빅테크 실적 시즌", datetime.date(2026, 12, 9))
    assert got == [("2026-12-30", "FOMC 의사록"), ("2027-01", "1월 말 빅테크 실적 시즌")]


def test_deadline_and_range():
    from hublib.agenda import parse_title
    a = parse_title("~12/16(수) 프벤쌤 1:1 상담 신청 · 12/13(일) 탱이쌤 특강", datetime.date(2026, 12, 9))
    assert [(e["date"], e["text"], e["until"]) for e in a] == [
        ("2026-12-16", "프벤쌤 1:1 상담 신청", True), ("2026-12-13", "탱이쌤 특강", False)]
    b = parse_title("12/14~15 마이애미 G20 정상회의", datetime.date(2026, 12, 14))
    assert (b[0]["date"], b[0]["end"], b[0]["text"]) == ("2026-12-14", "2026-12-15", "마이애미 G20 정상회의")


def test_local_time_noise_is_dropped():
    got = _p("12/18(현지) · 한국 시간 12/19 마러라고 한미 정상회담 → 12/21 나스닥100 리밸런싱", datetime.date(2026, 12, 17))
    assert got == [("2026-12-19", "마러라고 한미 정상회담"), ("2026-12-21", "나스닥100 리밸런싱")]


def test_title_without_dates():
    assert _p("EU 집행위원회의 테슬라 FSD(감독형) 공식 승인 — 날짜는 원문에 없음") == []


def test_ratio_like_numbers_are_not_dates():
    assert _p("금리 3/4 분위 · 24/7 거래 시작") == []


def test_far_date_needs_weekday():
    assert _p("2/24(수) 엔비디아 실적") == [("2027-02-24", "엔비디아 실적")]
    assert _p("2/24 엔비디아 실적") == []


def _r(rid, titles):
    return {"type": "daily", "id": rid, "sort_date": rid,
            "next": [{"title": t, "desc": f"{rid} 설명", "why": ""} for t in titles]}


def test_build_agenda_latest_wording_wins_and_keeps_unique_older_items():
    from hublib.agenda import build_agenda
    a = build_agenda([
        _r("2026-12-18", ["12/23(수) 미 GDP · PCE", "12/29(화) SK하이닉스 3분기 배당", "12/19(토) 한미 정상회담"]),
        _r("2026-12-21", ["12/23(수) 미 11월 PCE·근원 PCE · 3분기 GDP 확정치", "2027년 1월 CES"])])
    by = {e["date"]: e for e in a["events"]}
    assert by["2026-12-23"]["items"] == ["미 11월 PCE·근원 PCE", "3분기 GDP 확정치"], "같은 일정은 최신 표현 하나만"
    assert by["2026-12-23"]["id"] == "2026-12-21" and by["2026-12-23"]["desc"] == "2026-12-21 설명"
    assert by["2026-12-29"]["items"] == ["SK하이닉스 3분기 배당"], "최신 리포트에 없는 일정도 남는다"
    assert [e["date"] for e in a["events"]] == sorted(by)
    assert a["months"] == [{"month": "2027-01", "items": ["CES"]}]
    assert a["asof"] == "2026-12-21"


def test_build_agenda_drops_events_before_latest_report():
    from hublib.agenda import build_agenda
    a = build_agenda([_r("2026-12-18", ["12/19(토) 한미 정상회담"]), _r("2026-12-21", ["12/23(수) PCE"])])
    assert [e["date"] for e in a["events"]] == ["2026-12-23"]


def test_separator_inside_parentheses_does_not_split_items():
    from hublib.agenda import build_agenda
    a = build_agenda([_r("2026-12-21", ["12/28(월) 삼성SDI 배터리(50S · 50U) 공개 · 배당 매수 마감"])])
    assert a["events"][0]["items"] == ["삼성SDI 배터리(50S · 50U) 공개", "배당 매수 마감"]


def test_months_only_after_the_current_month():
    from hublib.agenda import build_agenda
    a = build_agenda([_r("2026-12-21", ["12월 중 사이버캡 인도 목표", "2027년 1월 CES"])])
    assert [m["month"] for m in a["months"]] == ["2027-01"]


def test_bare_time_word_is_not_an_item():
    assert _p("12/23(수) 새벽 · 일본은행") == [("2026-12-23", "일본은행")]


def test_build_agenda_empty():
    from hublib.agenda import build_agenda
    assert build_agenda([]) == {"events": [], "months": [], "asof": ""}


def test_past_statistics_month_is_not_next_years_event():
    """'7월 CPI 결과' 는 8월에 나온 지난달 통계다 — 내년 7월 일정이 아니다."""
    assert _p("7월 CPI 결과의 첫 반영", datetime.date(2026, 8, 12)) == []
    assert _p("12월 CPI 발표 여파", datetime.date(2027, 1, 13)) == []
    assert _p("1월 CES 개막", datetime.date(2026, 12, 21)) == [("2027-01", "CES 개막")]


def test_leap_day_of_the_coming_year():
    assert _p("2/29(화) 옵션 만기", datetime.date(2027, 12, 20)) == [("2028-02-29", "옵션 만기")]
