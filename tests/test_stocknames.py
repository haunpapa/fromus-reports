# -*- coding: utf-8 -*-
"""종목 이름 확정 (hublib.stocknames) — 토큰은 전부 실제 리포트의 .sector-stocks 에서 옮겨 왔다."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def book():
    from hublib.stocknames import NameBook
    return NameBook(listing=["삼성전자", "삼성전자우", "SK하이닉스", "SK스퀘어", "삼성전기", "한화에어로스페이스", "삼성에스디에스",
                             "레인보우로보틱스", "HD한국조선해양", "LS ELECTRIC", "JYP Ent.", "NH투자증권", "NAVER", "E8", "대상",
                             "하나금융지주", "키움증권", "미래에셋증권", "미래에셋생명", "현대차", "기아", "LG전자"],
                    extra=["애플", "테슬라", "구글"], fallback=False)


def _names(book, raw):
    return [n for n, _ in book.resolve(raw)]


@pytest.mark.parametrize("raw,name,ann", [
    ("현대차 +15.23%", "현대차", "+15.23%"),
    ("삼성전자 −0.50%", "삼성전자", "−0.50%"),
    ("갤럭시아머니트리 +18.25%(14:03)", "갤럭시아머니트리", "+18.25% (14:03)"),
    ("삼성전자 HBM4E", "삼성전자", "HBM4E"),
    ("JYP Ent. +3.1%", "JYP Ent.", "+3.1%"),
    ("E8 +29.9%", "E8", "+29.9%"),
    ("KODEX 반도체레버리지 −0.50%", "KODEX 반도체레버리지", "−0.50%"),
    ("① SK하이닉스 3,250억", "SK하이닉스", "3,250억"),
])
def test_name_and_annotation(book, raw, name, ann):
    assert book.resolve(raw) == [(name, ann)]


@pytest.mark.parametrize("raw,name", [
    ("한화에어로 +2%", "한화에어로스페이스"), ("삼성SDS +10.08%", "삼성에스디에스"), ("레인보우로보 +1%", "레인보우로보틱스"),
    ("HD한국조선 +1%", "HD한국조선해양"), ("LS일렉 +1%", "LS일렉트릭"), ("LS ELECTRIC +1%", "LS일렉트릭"), ("JYP +1%", "JYP Ent."),
    ("NH증권 +1%", "NH투자증권"), ("NAVER +1%", "네이버"), ("하닉 +1%", "SK하이닉스")])
def test_aliases_and_unique_prefix_share_one_name(book, raw, name):
    assert _names(book, raw) == [name]


def test_ambiguous_prefix_is_not_guessed(book):
    assert _names(book, "미래에셋") == []


def test_bundled_names_are_split(book):
    assert _names(book, "삼성전자·삼성전기·SK스퀘어") == ["삼성전자", "삼성전기", "SK스퀘어"]
    assert _names(book, "현대차, 기아") == ["현대차", "기아"]


@pytest.mark.parametrize("raw", [
    "북미 +3.2%", "증권 +2.1%", "기계 +1.2%", "기계·장비 +1.0%", "전기·전자 −3.1%", "코스닥 +1.6%", "투신 +1,705억", "연기금", "사모",
    "외국인 +3%", "하나 인버스 +2%", "키움 인버스 2X", "미래에셋 레버리지 −3%", "27일", "3분기 실적", "반도체 업종 +4%", "나스닥 +1%",
    "원/달러 −0.4%", "상승 종목 612개", "", "   "])
def test_labels_are_not_stocks(book, raw):
    assert book.resolve(raw) == []


def test_unknown_foreign_or_delisted_name_needs_a_price_change(book):
    assert _names(book, "레딧 +7.1%") == ["레딧"]
    assert _names(book, "카프로 −29.9%") == ["카프로"]
    assert book.resolve("협상 타결") == []


def test_committed_names_cover_a_failed_listing():
    from hublib.stocknames import NameBook
    book = NameBook(listing=[])
    assert _names(book, "알테오젠 상승") == ["알테오젠"]
    assert book.resolve("증권 +2.1%") == []


def test_quote_key_maps_back_to_exchange_name(book):
    assert book.quote_key("네이버") == "NAVER"
    assert book.quote_key("LS일렉트릭") == "LS ELECTRIC"
    assert book.quote_key("현대차") == "현대차"


@pytest.mark.parametrize("ann,pct", [("+15.23%", 15.23), ("−0.50%", -0.5), ("상한가(+30%) ", 30.0), ("3,250억", None), ("HBM4E", None),
                                     ("+18.25% (14:03)", 18.25), ("비중 12%", None), ("▲4.21%", 4.21), ("▼6.2%", -6.2)])
def test_pct_of(ann, pct):
    from hublib.stocknames import pct_of
    assert pct_of(ann) == pct


@pytest.mark.parametrize("raw,names", [
    ("투신: SK하이닉스 1,174억", ["SK하이닉스"]), ("연기금 삼성전기 367억(10일 연속)", ["삼성전기"]),
    ("현대차 · 기아 강세", ["현대차", "기아"]), ("LG전자 · 2.5MW급 CDU 인증", ["LG전자"]),
    ("외국인 전기·전자 −1.34조", []), ("코스닥 외국인 −443억", [])])
def test_buyer_prefix_and_spaced_bundles(book, raw, names):
    assert _names(book, raw) == names


@pytest.mark.parametrize("raw", ["SK하이닉스 레버리지 ETF 4종 +20%", "SK하이닉스 인버스2X ETN류 −14%", "삼성전자 곱버스 −3%",
                                 "HLB 계열 7종목 상한가", "원/달러 1,386.51", "KODEX 2,284억", "KODEX 3,080", "TIGER 866"])
def test_derivatives_and_bare_brands_are_not_the_stock(book, raw):
    """레버리지 상품의 등락률이 원래 종목의 등락률로 기록되면 안 된다."""
    assert book.resolve(raw) == []


@pytest.mark.parametrize("raw,name", [("KODEX 200 93,299", "KODEX 200"), ("KODEX 레버리지 2,284억", "KODEX 레버리지"),
                                      ("TIGER 미국나스닥100 86.3", "TIGER 미국나스닥100"), ("KODEX 200선물인버스2X −4%", "KODEX 200선물인버스2X")])
def test_etf_keeps_product_name_without_amount(book, raw, name):
    assert _names(book, raw) == [name]


def test_foreign_share_suffix_is_hidden_but_still_quotable():
    from hublib.stocknames import NameBook
    b = NameBook(listing=["인제니아테라퓨틱스(Reg.S)"], fallback=False)
    assert _names(b, "인제니아테라퓨틱스 +5%") == ["인제니아테라퓨틱스"]
    assert b.quote_key("인제니아테라퓨틱스") == "인제니아테라퓨틱스(Reg.S)"


@pytest.mark.parametrize("short,name", [
    ("HD한국조선", "HD한국조선해양"), ("HD현대일렉", "HD현대일렉트릭"), ("SK이노", "SK이노베이션"), ("우리금융", "우리금융지주"), ("하나금융", "하나금융지주"),
    ("나라스페이스테크", "나라스페이스테크놀로지"), ("레인보우로보", "레인보우로보틱스"), ("주성엔지", "주성엔지니어링")])
def test_names_the_old_hub_used_are_aliases(short, name):
    """예전 허브에서 담아 둔 종목이 새 이름의 기록으로 이어진다."""
    from hublib.stocknames import ALIASES
    assert ALIASES[short.lower()] == name


def test_same_etf_with_different_spacing_is_one_name(book):
    first = _names(book, "TIGER 반도체 레버리지 +3.1%")
    assert first == _names(book, "TIGER 반도체레버리지 +2.0%") and len(first) == 1
