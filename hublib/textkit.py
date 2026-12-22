# -*- coding: utf-8 -*-
"""화면에 싣는 짧은 글 다듬기 — 자르기·사람 이름 정리. 순수 함수."""
import re

LEADER = "이혜나"
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u20E3\U0001F3FB-\U0001F3FF]")


def flat(text):
    return re.sub(r"\s+", " ", re.sub("[\u200b\u2060\ufeff]", "", text or "")).strip()


def clip(text, limit):
    """limit 자 안에서 낱말 단위로 자른다."""
    s = flat(text)
    if len(s) <= limit:
        return s
    cut = s.rfind(" ", int(limit * 0.7), limit)
    return s[:cut if cut > 0 else limit].rstrip(" ,·—") + "…"


def around(text, start, end, limit):
    """[start, end) 를 담은 문장을 중심으로 limit 자. 문장 하나가 더 길면 그 낱말 주변만."""
    s = text
    lo = max(s.rfind(p, 0, start) + len(p) if s.rfind(p, 0, start) >= 0 else 0 for p in (". ", "! ", "? ", "요 ", "다 "))
    if end - lo > limit:
        lo = max(0, start - limit // 3)
        lo = s.find(" ", lo, start) + 1 or lo
    body = clip(s[lo:], limit - 2)
    return ("…" if lo else "") + body


def person(name):
    """카톡 표시 이름 → 화면 이름. 'ㄱ 이혜나' → '이혜나 대표님', '황유정@id' → '황유정'."""
    s = _EMOJI.sub("", re.sub(r"@.*$", "", name or ""))
    s = re.sub(r"^[ㄱ-ㅎ]\s+", "", s).strip()
    return f"{LEADER} 대표님" if s == LEADER else s


def is_leader(name):
    return LEADER in (name or "")
