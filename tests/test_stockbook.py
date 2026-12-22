# -*- coding: utf-8 -*-
"""종목별 기록 (hublib.stockbook) — 리포트 카드·본문·채팅을 한 종목 아래 날짜순으로."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _book():
    from hublib.stocknames import NameBook
    return NameBook(["삼성전자", "삼성전자우", "현대차", "대상", "카카오", "카카오페이", "NAVER"], extra=["엔비디아"], fallback=False)


def _report(rid, sort_date=None, **kw):
    return {"type": "weekly" if "W" in rid else "daily", "id": rid, "sort_date": sort_date or rid, "sectors": [], "insights": [],
            "timeline": [], "actions": [], "next": [], "readings": [], "tickers": [], **kw}


def _card(*stocks, name="자동차 · 로봇", note="그룹주 강세"):
    return {"name": name, "sub": "", "stocks": list(stocks), "note": note}


def _chat(*mentions, name="엔비디아", news=()):
    return {"stocks": {name: {"market": "US", "ticker": "NVDA", "mentions": list(mentions), "news": list(news)}}}


def _m(date, text, sharer="ㄱ 이혜나", typ="view"):
    return {"date": date, "sharer": sharer, "type": typ, "snippet": text[:180], "full": text}


def _build(reports, chat=None):
    from hublib.stockbook import build_stockbook
    return build_stockbook(reports, chat or {}, _book())


def test_card_row_has_change_and_source():
    b = _build([_report("2026-12-21", sectors=[_card("현대차 +15.23%")])])
    row = b["detail"]["현대차"]["rows"][0]
    assert (row["d"], row["id"], row["k"], row["t"], row["p"]) == ("2026-12-21", "2026-12-21", "card", "자동차 · 로봇", 15.23)
    assert b["index"][0]["n"] == "현대차" and b["index"][0]["p"] == [15.23, "2026-12-21"]


def test_rows_are_newest_first_with_weekly_on_its_real_date():
    b = _build([_report("2026-W27", "2026-07-03", sectors=[_card("현대차")]), _report("2026-12-21", sectors=[_card("현대차")]),
                _report("2026-08-10", sectors=[_card("현대차")])])
    assert [r["d"] for r in b["detail"]["현대차"]["rows"]] == ["2026-12-21", "2026-08-10", "2026-07-03"]


def test_body_mentions_match_whole_names_only():
    rep = _report("2026-12-21", timeline=[
        {"when": "09:00", "title": "삼성전자우 신고가", "desc": "우선주만 올랐다", "tags": []},
        {"when": "10:00", "title": "카카오페이 급등", "desc": "결제 정책 기대", "tags": []},
        {"when": "11:00", "title": "반도체", "desc": "외국인은 삼성전자를 샀다. 전 국민을 대상으로 한 지원금도 나온다.", "tags": []}])
    b = _build([rep])
    assert [r["t"] for r in b["detail"]["삼성전자"]["rows"]] == ["반도체"]
    assert "카카오" not in b["detail"] and "대상" not in b["detail"], "'대상으로'·'카카오페이' 가 다른 종목으로 읽히면 안 된다"
    assert "카카오페이" in b["detail"] and "삼성전자우" in b["detail"]


def test_two_letter_names_need_card_evidence():
    """'반등 채비를 마쳤다'의 채비, '러셀 리밸런싱'의 러셀은 상장사 이름과 같지만 종목 이야기가 아니다."""
    from hublib.stockbook import build_stockbook
    from hublib.stocknames import NameBook
    book = NameBook(["채비", "기아", "모비스", "현대모비스"], fallback=False)
    body = [{"when": "", "title": "장 마감", "desc": "반등 채비를 마쳤고 기아는 올랐다. 모비스도 강했다.", "tags": []}]
    b = build_stockbook([_report("2026-12-21", timeline=body, sectors=[_card("기아 +7%")])], {}, book)
    assert set(b["detail"]) == {"기아", "현대모비스"}, "별칭('모비스')은 원래 종목으로"


def test_gold_is_not_matched_by_weekday_letter():
    b = _build([_report("2026-12-21", timeline=[{"when": "", "title": "12/25(금) 휴장", "desc": "금 요일", "tags": []}])],
               _chat(_m("2026-12-20", "금값이 올랐어요"), name="금(Gold)"))
    assert [r["d"] for r in b["detail"]["금(Gold)"]["rows"]] == ["2026-12-20"]


def test_body_snippet_is_the_sentence_around_the_name():
    long = "첫 문장은 물가 이야기예요. " * 12 + "현대차는 로봇 기대로 올랐어요. " + "끝 문장은 금리 이야기예요. " * 12
    b = _build([_report("2026-12-21", timeline=[{"when": "", "title": "마감", "desc": long, "tags": []}])])
    text = b["detail"]["현대차"]["rows"][0]["x"]
    assert "현대차는 로봇 기대로 올랐어요" in text and len(text) <= 260


def test_chat_keeps_opinions_drops_bot_research_and_duplicates():
    b = _build([], _chat(_m("2026-12-21", "엔비디아는 고점 대비 절반까지 왔어요"), _m("2026-12-21", "엔비디아는 고점 대비 절반까지 왔어요"),
                         _m("2026-12-20", "엔비디아 마감 브리핑", sharer="김병철(봇)"), _m("2026-12-19", "엔비디아 기사", typ="research")))
    rows = b["detail"]["엔비디아"]["rows"]
    assert [(r["d"], r["k"], r["by"]) for r in rows] == [("2026-12-21", "chat", "이혜나 대표님")]


def test_naver_news_credit_is_not_a_naver_mention():
    b = _build([], _chat(_m("2026-12-20", "산타랠리 펼쳐질까 출처 : 네이버 뉴스"), _m("2026-12-19", "네이버는 광고가 늘었어요"), name="네이버"))
    assert [r["d"] for r in b["detail"]["네이버"]["rows"]] == ["2026-12-19"]


def test_ticker_change_updates_index_but_adds_no_row():
    rep = _report("2026-12-21", tickers=[{"name": "엔비디아", "pct": 2.5, "asof": "18일"}, {"name": "나스닥", "pct": 1.0, "asof": ""}])
    b = _build([rep], _chat(_m("2026-12-01", "엔비디아 이야기")))
    nv = next(s for s in b["index"] if s["n"] == "엔비디아")
    assert nv["p"] == [2.5, "2026-12-21", "18일"] and len(b["detail"]["엔비디아"]["rows"]) == 1
    assert all(s["n"] != "나스닥" for s in b["index"])


def test_news_is_https_only_deduped_and_capped():
    from hublib.stockbook import NEWS_KEEP
    news = [{"date": "2026-12-%02d" % (i % 28 + 1), "title": f"뉴스{i}", "outlet": "한경", "url": f"https://x.kr/{i}"} for i in range(60)]
    b = _build([], _chat(_m("2026-12-21", "엔비디아"), news=[*news, news[0], {"date": "2026-12-22", "title": "나쁜 링크", "url": "javascript:alert(1)"}]))
    got = b["detail"]["엔비디아"]["news"]
    assert len(got) == NEWS_KEEP and got[0]["d"] == "2026-12-28" and all(n["u"].startswith("https://") for n in got)


def test_index_has_recent_count_and_latest_line():
    b = _build([_report("2026-12-21", sectors=[_card("현대차 +15.23%")]), _report("2026-12-01", sectors=[_card("현대차")]),
                _report("2026-08-01", sectors=[_card("현대차")])])
    s = b["index"][0]
    assert (s["c"], s["r"], s["d"]) == (3, 2, "2026-12-21") and s["x"].startswith("자동차 · 로봇")


def test_index_line_is_a_sentence_about_the_stock():
    """카드 제목('반도체')은 종목 소식이 아니다. 이름이 나온 가장 최근 문장과 그 날짜를 싣는다."""
    from hublib.stockbook import _line
    rows = [{"d": "2026-12-21", "k": "card", "t": "반도체", "x": "두 대형주가 함께 올랐어요"},
            {"d": "2026-12-19", "k": "chat", "by": "이혜나 대표님", "x": "오늘은 쉬어요. 삼성전자 저도 모으는 중입니다"}]
    assert _line("삼성전자", rows) == ("이혜나 대표님: …삼성전자 저도 모으는 중입니다", "2026-12-19")
    assert _line("삼성전자", rows[:1]) == ("반도체: 두 대형주가 함께 올랐어요", "2026-12-21")


def test_sectors_listed_most_frequent_first():
    b = _build([_report("2026-12-21", sectors=[_card("현대차", name="현대차그룹 급등"), _card("삼성전자", name="반도체 대형주")])])
    assert b["detail"]["현대차"]["sectors"] == ["자동차·현대차그룹"]
    b = _build([_report("2026-12-21", sectors=[_card("현대차", name="CES 예고편")])])
    assert b["detail"]["현대차"]["sectors"] == [], "분류되지 않은 카드 제목은 섹터가 아니다"


def test_shard_letters_are_stable():
    from hublib.stockbook import SHARDS, shard_of
    assert shard_of("삼성전자") == shard_of("삼성전자") and len(SHARDS) == 8
    assert {shard_of(n) for n in ("삼성전자", "현대차", "엔비디아", "카카오")} <= set(SHARDS)


def test_sharer_names_are_cleaned():
    from hublib.textkit import person
    assert [person(x) for x in ("ㄱ 이혜나", "밝쌤👩🏻‍🏫", "황유정@ggulmoney_ssam", "임희성")] == ["이혜나 대표님", "밝쌤", "황유정", "임희성"]


def test_peers_come_from_the_same_sector_card():
    days = ("2026-12-18", "2026-12-21")
    b = _build([_report(d, sectors=[_card("현대차", "삼성전자"), _card("현대차", "NAVER", name="코스피 외국인 순매수 TOP"), _card("현대차", "카카오", name="약세 종목")]) for d in days])
    assert b["detail"]["현대차"]["peers"] == [["삼성전자", 2]], "수급·시황 카드에 같이 실린 것은 함께 움직인 종목이 아니다"


def test_peers_need_two_cards_within_the_window():
    once = _build([_report("2026-12-21", sectors=[_card("현대차", "삼성전자")])])
    assert once["detail"]["현대차"]["peers"] == []
    old = _build([_report("2026-05-04", sectors=[_card("현대차", "삼성전자")]), _report("2026-05-06", sectors=[_card("현대차", "삼성전자")]),
                  _report("2026-12-21", sectors=[_card("현대차")])])
    assert old["detail"]["현대차"]["peers"] == [], "반년 전에 함께 나온 것까지 지금 이야기처럼 보여 주지 않는다"
