# -*- coding: utf-8 -*-
"""흐름 화면 자료 — 섹터 이야기가 늘었나 줄었나, 지수가 어떻게 움직였나, 대표님이 무엇을 되풀이해 말했나.

섹터는 카드 제목으로만 나눈다. 달마다 리포트 수가 다르므로 카드 개수가 아니라 '그 섹터가 나온 데일리 편수'로 센다.
"""
import collections
import re

from hublib import krx
from hublib.board import report_indices
from hublib.config import PRINCIPLE_BUCKETS
from hublib.quotes import is_closed
from hublib.stockbook import sector_themes
from hublib.stocknames import pct_of
from hublib.textkit import clip, flat, is_leader

MONTHS_KEEP = 12               # 막대는 최근 한 해만 — 더 길면 휴대폰에서 글자가 겹치고 같은 달 이름이 두 번 나온다
WINDOW = 20                    # 최근 이만큼의 데일리를 그 앞의 같은 편수와 견준다
CARDS_KEEP, STOCKS_KEEP, SAY_KEEP = 24, 8, 5
CARD_TEXT, SAY_TEXT = 280, 220
SOURCE_CUT = 200               # aggregate 가 원칙 문장을 여기서 자른다
_kr_ended, _us_ended = krx.has_ended, lambda day, now: is_closed("^IXIC", day, now)
INDICES = {"코스피": _kr_ended, "코스닥": _kr_ended, "원/달러": lambda _day, _now: True, "나스닥": _us_ended}      # 원/달러는 리포트에 적힌 마감 값이다
_CLOCK = re.compile(r"^(?:\d{1,2}일(?:\([월화수목금토일]\))?\s*)?\d{1,2}:\d{2}(?:\s*~\s*\d{1,2}:\d{2})?\s*·\s*")      # '17:59~18:01 · ' — 채팅방에서만 뜻이 있다
_QUOTES = "\"“”"
SPEECH_SRC = ("대표님", "핵심메시지")      # 말을 그대로 옮긴 것이 먼저
LOOSE_WORDS = {"현금은", "현금("}   # 집계에는 쓰지만 이 말만으로는 현금 비중 이야기라고 할 수 없다(증여·저축)


def _month(r):
    return r["sort_date"][:7]


def _card_stocks(raws, book):
    out = []
    for raw in raws or []:
        got = book.resolve(raw)
        out += [[name, pct_of(ann) if len(got) == 1 else None] for name, ann in got]
    return out


def _sector_cards(dailies, book):
    """{섹터: [(카드, 이 섹터만 다룬 카드인가)]} — 최신순."""
    cards = collections.defaultdict(list)
    for r in reversed(dailies):
        for sec in r.get("sectors") or []:
            card = {"d": r["sort_date"], "id": r["id"], "n": flat(sec["name"]), "x": clip(sec.get("note"), CARD_TEXT), "s": _card_stocks(sec.get("stocks"), book)}
            themes = sector_themes(sec["name"])
            for theme in themes:
                cards[theme].append((card, len(themes) == 1))
    return cards


def _sectors(dailies, months, book):
    ids = [r["id"] for r in dailies]
    recent, before = set(ids[-WINDOW:]), set(ids[-WINDOW * 2:-WINDOW])

    def one(theme, found):
        cards = [c for c, _ in found]
        seen = {c["id"]: c["d"][:7] for c in cards}
        by = collections.Counter(seen.values())
        names = collections.Counter(n for c, alone in found if alone for n in dict(map(tuple, c["s"])))
        return {"t": theme, "now": len(seen.keys() & recent), "was": len(seen.keys() & before), "by": [by[m] for m in months], "last": cards[0]["d"],
                "stocks": [[n, k] for n, k in names.most_common(STOCKS_KEEP) if k > 1], "cards": cards[:CARDS_KEEP]}

    rows = [one(t, c) for t, c in _sector_cards(dailies, book).items()]
    return sorted(rows, key=lambda s: (-s["now"], -s["was"], -sum(s["by"]), s["t"]))


def _indices(series, dailies, now):
    """장이 끝난 날만 잇는다. 야후 지수가 하루 늦은 날은 리포트에 적힌 값으로 잇는다 — 오늘 화면의 숫자와 어긋나지 않게."""
    out = []
    for name, ended in INDICES.items():
        points = {p["date"]: p["value"] for p in series.get(name) or [] if ended(p["date"], now)}
        last = max(points, default="")
        late = {r["sort_date"]: i["v"] for r in dailies if r["sort_date"] > last for i in report_indices(r.get("indicators")) if i["n"] == name}
        points = {**points, **{d: float(v.replace(",", "")) for d, v in late.items() if re.fullmatch(r"[\d,]+(\.\d+)?", v)}} if points else {}
        if len(points) > 1:
            days = sorted(points)
            out.append({"n": name, "d": days, "v": [round(points[d], 2) for d in days]})
    return out


def _spoken(text, limit, cut=None):
    """시각 표시를 떼고 다듬는다. 원문이 cut 자에서 잘려 온 글은 마지막 낱말을 버리고 '…' 로 맺는다."""
    s = _CLOCK.sub("", flat(text))
    return clip(s, min(limit, len(s) - 1) if cut and len(text) >= cut else limit)


def _shows(text, words):
    """원칙 낱말이 눈에 보이는가 — '현금확보'처럼 붙여 쓴 것도 인정한다."""
    packed = text.replace(" ", "")
    return any(w.replace(" ", "") in packed for w in words if w not in LOOSE_WORDS)


def _said(p):
    """원칙의 근거 발언 — 그 원칙의 낱말이 보이는 것만, 하루에 하나, 최신순. 다른 쌤의 말과 리포트가 쓴 글은 뺀다."""
    words = next((kws for name, _, kws in PRINCIPLE_BUCKETS if name == p["principle"]), ())
    shown = [o for o in p["occurrences"] if o["source"] in SPEECH_SRC and is_leader(o.get("by")) and _shows(o["text"], words)]
    best = {o["sort_date"]: o for o in sorted(shown, key=lambda o: -SPEECH_SRC.index(o["source"]))}
    return [{"d": d, "id": best[d]["id"], "x": _spoken(best[d]["text"], SAY_TEXT, cut=SOURCE_CUT)} for d in sorted(best, reverse=True)[:SAY_KEEP]]


def _principles(principles, months):
    def one(p):
        title, _, why = p["principle"].partition(" — ")
        by = collections.Counter(o["sort_date"][:7] for o in p["occurrences"])
        return {"t": title, "x": why, "n": p["count"], "by": [by[m] for m in months], "say": _said(p)}
    return [one(p) for p in principles]


def _views(reports):
    """날짜별 대표님 관점, 최신순. 집계(stance)는 요점을 네 개·80자에서 끊으므로 리포트에서 바로 읽는다."""
    out = []
    for r in reports:
        said = next((i for i in r.get("insights") or [] if is_leader(i["name"])), None)
        points = [k["title"] for k in said["key_messages"]] or [b["text"] for b in said["bullets"]] if said else []
        if points or (said and said["quote"]):
            out.append({"d": r["sort_date"], "id": r["id"], "h": flat(r.get("headline")), "q": flat(said["quote"]).strip(_QUOTES), "p": [_spoken(p, SAY_TEXT) for p in points]})
    return sorted(out, key=lambda v: v["d"], reverse=True)


def build_trend(reports, agg, book, now):
    """agg: aggregate() 결과(series·principles), now: 한국 시각. 입력은 변경하지 않는다."""
    dailies = sorted((r for r in reports if r["type"] == "daily"), key=lambda r: r["sort_date"])
    per_month = collections.Counter(map(_month, dailies))
    months = sorted(per_month)[-MONTHS_KEEP:]
    return {"window": min(WINDOW, len(dailies)), "months": [[m, per_month[m]] for m in months], "asof": dailies[-1]["sort_date"] if dailies else "",
            "sectors": _sectors(dailies, months, book), "indices": _indices(agg.get("series") or {}, dailies, now),
            "principles": _principles(agg.get("principles") or [], months), "views": _views(reports)}
