# -*- coding: utf-8 -*-
"""찾기 색인 — 리포트 내용·대표님 말·용어를 날짜순 항목으로. {k 종류, d 날짜, t 제목, x 내용, id 리포트, by 말한 사람}."""
import datetime

from hublib.textkit import LEADER, clip, flat, is_leader, person

TEXT_MAX = 280
CHAT_MIN = 25                    # 이보다 짧은 채팅('적립완료입니다')은 다시 찾을 일이 없다
RECENT_DAYS = 90                 # 먼저 받는 조각의 범위


def _item(kind, r, title, text, by=""):
    return {"k": kind, "d": r["sort_date"], "id": r["id"], "t": clip(title, 140), "x": clip(text, TEXT_MAX), **({"by": by} if by else {})}


def _report_items(r):
    if r.get("headline"):
        yield _item("리포트", r, r["headline"], r.get("subhead"))
    for t in r.get("timeline") or []:
        yield _item("리포트", r, t.get("title"), t.get("desc"))
    for s in r.get("sectors") or []:
        yield _item("리포트", r, s.get("name"), " · ".join([*(s.get("stocks") or []), s.get("note") or ""]))
    for i in r.get("insights") or []:
        name = i.get("name") or ""
        kind = "대표님" if is_leader(name) else "리포트"
        if i.get("quote"):
            yield _item(kind, r, i["quote"], "", name)
        for k in i.get("key_messages") or []:
            yield _item(kind, r, k.get("title"), k.get("desc"), name)
    for d in r.get("readings") or []:
        yield _item("리포트", r, d.get("title"), d.get("body"))


def _glossary_items(reports):
    """같은 용어는 최신 설명만."""
    latest = {}
    for r in sorted(reports, key=lambda r: r["sort_date"]):
        for g in r.get("glossary") or []:
            term = flat(g.get("title"))
            if term:
                latest[term] = _item("용어", r, term, g.get("body"))
    return list(latest.values())


def _leader_messages(chat):
    """대표님 채팅 원문 후보 — 같은 글이 할 일·전략·종목 멘션에 나뉘어 들어 있다."""
    for key, field in (("strategy", "desc"), ("actions", "text"), ("readings", "body"), ("glossary", "body")):
        for m in chat.get(key) or []:
            yield m.get("date"), m.get("sharer"), m.get(field)
    for s in (chat.get("stocks") or {}).values():
        for m in s.get("mentions") or []:
            if m.get("type") in ("view", "position"):
                yield m.get("date"), m.get("sharer"), m.get("full") or m.get("snippet")


def _chat_items(chat):
    best = {}
    for date, sharer, text in _leader_messages(chat):
        text = flat(text)
        if not date or not is_leader(sharer) or len(text) < CHAT_MIN:
            continue
        key = (date, text[:24])
        if len(text) > len(best.get(key, "")):
            best[key] = text
    return [{"k": "대표님", "d": d, "id": "", "t": "", "x": clip(t, TEXT_MAX), "by": person(LEADER)} for (d, _), t in best.items()]


def build_find(reports, chat):
    """최신순 전체 색인."""
    items = [i for r in reports for i in _report_items(r)] + _glossary_items(reports) + _chat_items(chat or {})
    return sorted((i for i in items if i["t"] or i["x"]), key=lambda i: i["d"], reverse=True)


def split_find(items, latest):
    """(최근 RECENT_DAYS 일, 그 이전) — 최신순 화면이라 최근 조각만으로 먼저 보여 줄 수 있다."""
    if not latest:
        return items, []
    cut = (datetime.date.fromisoformat(latest) - datetime.timedelta(days=RECENT_DAYS)).isoformat()
    return [i for i in items if i["d"] >= cut], [i for i in items if i["d"] < cut]
