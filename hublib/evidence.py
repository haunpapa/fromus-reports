# -*- coding: utf-8 -*-
"""종목 '왜 언급됐나'의 근거 고르기 — 그 종목 이름이 실제로 나오는 기록만 남긴다.

리포트 카드 하나에 여러 종목이 묶이면 설명은 대개 한두 종목 이야기인데 기록은 묶인 종목 모두에 붙는다.
그대로 AI 에 넘기면 "직접 언급은 없어요" 같은 문장이 화면에 나온다(2026-12-23: 30개 중 6개).
"""
import re

from hublib.config import talk_mentions
from hublib.stockbook import SPOKEN
from hublib.stocknames import ALIASES, OFFICIAL_TO_HUB, load_fallback_names

NOTE_CHARS = 160          # AI 에 넘기는 설명 길이
_LEAD_CHARS = 100         # 이름이 뒤쪽에 있을 때 이름 앞에 남기는 최대 길이
_SPACED = {"LG CNS": "LG씨엔에스"}      # 띄어 써서 ALIASES("lgcns")에 안 걸리는 표기


def _pattern(name):
    """영문·숫자로 시작하거나 끝나는 이름은 단어 경계를 본다 — 'SK' 가 'SKT', 'ms' 가 'systems' 에 걸리지 않게."""
    head = r"(?<![A-Za-z0-9])" if re.match(r"[A-Za-z0-9]", name) else ""
    tail = r"(?![A-Za-z0-9])" if re.search(r"[A-Za-z0-9]$", name) else ""
    return head + re.escape(name) + tail


class NameFinder:
    """글에서 종목 이름이 나오는 위치를 찾는다. 긴 이름을 먼저 맞춰 'SK하이닉스' 를 'SK' 로 읽지 않는다."""

    def __init__(self, names):
        listed = {n: n for n in load_fallback_names()}
        spoken = {form.lower(): name for form, name in {**listed, **ALIASES, **SPOKEN, **OFFICIAL_TO_HUB, **_SPACED, **{n: n for n in names}}.items()}
        self._name_of = spoken
        self._re = re.compile("|".join(_pattern(n) for n in sorted(spoken, key=len, reverse=True)), re.I)
        self._seen = {}

    def positions(self, text):
        """글 → {종목명: 처음 나온 위치}."""
        if text not in self._seen:
            found = {}
            for m in self._re.finditer(text):
                found.setdefault(self._name_of.get(m.group(0).lower(), ""), m.start())
            self._seen[text] = found
        return self._seen[text]


def _label(m):
    return m.get("label") or m.get("theme") or ""


def direct_mentions(stock, finder):
    """이름이 제목이나 설명에 나오는 기록만(등락률만 있는 티커 기록은 애초에 근거가 아니다)."""
    name = stock.get("name") or ""
    return [m for m in talk_mentions(stock) if name in finder.positions(_label(m)) or name in finder.positions(m.get("note") or "")]


def excerpt(name, note, finder, limit=NOTE_CHARS):
    """설명에서 이름이 들어 있는 부분. 이름이 뒤쪽이면 그 문장부터 자르고, 남는 길이는 앞 문맥으로 채운다."""
    pos = finder.positions(note).get(name, 0)
    if pos + len(name) <= limit:
        return note[:limit]
    start = min(max(note.rfind(". ", 0, pos) + 2, pos - _LEAD_CHARS), max(0, len(note) - limit))
    return note[start:start + limit]
