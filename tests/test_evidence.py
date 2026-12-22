# -*- coding: utf-8 -*-
"""종목 이유의 근거 고르기 (hublib.evidence) — 문장은 실제 리포트 카드에서 옮겨 왔다."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SEMI = "어제 삼성전자는 +4.21%, SK하이닉스는 +1.80%였어요. 이틀을 합치면 삼성전자는 거의 제자리입니다."


@pytest.fixture(scope="module")
def finder():
    from hublib.evidence import NameFinder
    return NameFinder(["삼성전자", "삼성전자우", "SK하이닉스", "SK스퀘어", "SK", "LS", "기아", "에코프로", "에코프로비엠", "JYP Ent.", "BYC", "코세스",
                       "LS일렉트릭", "LG씨엔에스", "LG", "LIG넥스원", "이닉스"])


def _stock(name, *mentions):
    return {"name": name, "mentions": [{"date": "2026-12-22", "source": "테마", **m} for m in mentions]}


def test_card_shared_by_several_stocks_is_evidence_only_for_named_ones(finder):
    from hublib.evidence import direct_mentions
    card = {"label": "반도체 · 전자부품", "note": SEMI}
    assert len(direct_mentions(_stock("SK하이닉스", card), finder)) == 1
    assert direct_mentions(_stock("SK스퀘어", card), finder) == []


def test_name_in_card_title_counts(finder):
    from hublib.evidence import direct_mentions
    assert direct_mentions(_stock("기아", {"label": "기아 · 신차", "note": "출고가 늘었어요."}), finder)
    assert direct_mentions(_stock("기아", {"theme": "기아 · 신차"}), finder)          # label 이 없으면 theme, note 가 없어도 된다


@pytest.mark.parametrize("name,text", [
    ("SK", "SK하이닉스가 올랐어요"), ("SK", "SKT 는 내렸어요"), ("LS", "LS일렉트릭 수주"), ("LS", "TOOLS 업체"),
    ("에코프로", "에코프로비엠은 강보합"), ("삼성전자", "삼성전자우만 올랐어요"),
])
def test_longer_name_or_word_is_not_mistaken_for_short_name(finder, name, text):
    assert name not in finder.positions(text)


@pytest.mark.parametrize("name,text", [
    ("SK", "지주사 SK는 올랐어요"), ("SK하이닉스", "하닉이 버텼어요"), ("삼성전자", "삼전·하닉 모두 하락"), ("SK하이닉스", "sk하이닉스 강세"),
    ("LS일렉트릭", "LS ELECTRIC은 3분기"), ("LG씨엔에스", "LG CNS는 플랫폼을"), ("LIG넥스원", "LIG디펜스앤에어로스페이스는"),
    ("SK하이닉스", "삼전·하이닉스 PER"), ("JYP Ent.", "JYP Ent.는 약세"), ("BYC", "BYC(+3.1%)와"),
])
def test_names_are_found_with_particles_aliases_and_case(finder, name, text):
    assert name in finder.positions(text)


@pytest.mark.parametrize("name,text", [("LG", "LG CNS는 플랫폼을"), ("이닉스", "하이닉스 PER"), ("SK", "SK바이오팜 신약")])
def test_other_listed_companies_are_not_mistaken(finder, name, text):
    """SK바이오팜은 넘긴 목록에 없다 — 거래소 상장 목록으로 걸러야 한다."""
    assert name not in finder.positions(text)


def test_ticker_only_mentions_are_not_evidence(finder):
    from hublib.evidence import direct_mentions
    assert direct_mentions(_stock("SK하이닉스", {"source": "티커", "label": "오버뷰 티커", "note": "SK하이닉스 +0.2%"}), finder) == []


def test_excerpt_keeps_the_part_that_names_the_stock(finder):
    from hublib.evidence import NOTE_CHARS, excerpt
    assert excerpt("삼성전자", SEMI, finder) == SEMI[:NOTE_CHARS]
    late = "연료전지 도입 계획이 나왔어요. " * 12 + "코세스는 셀 장비를 맡았습니다."
    got = excerpt("코세스", late, finder)
    assert got == late[-NOTE_CHARS:]                              # 이름 문장이 짧으면 앞 문맥으로 채운다
    long_tail = late + " 뒤 문장입니다." * 30
    assert excerpt("코세스", long_tail, finder).startswith("코세스는 셀 장비")
    no_stop = "가" * 400 + "코세스는 셀 장비"                       # 문장이 끊기지 않아도 이름은 잘리지 않는다
    assert "코세스는" in excerpt("코세스", no_stop, finder) and len(excerpt("코세스", no_stop, finder)) <= NOTE_CHARS
    assert excerpt("코세스", "", finder) == ""
