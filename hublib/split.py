# -*- coding: utf-8 -*-
"""knowledge_base → 배포 청크. 순수 함수만 — 입력은 변경하지 않는다.

today            첫 화면에서 받는 유일한 청크
stocka ~ stockh  종목 상세 (stockbook.shard_of 로 고른다)
quotes·trend·find·findold·quiz  해당 화면을 열 때
core·glossary    화면은 쓰지 않는다. fromus-report 스킬(kb_context.py)과 검증 탭이 읽는 집계 데이터
"""

REPORT_FIELDS = ("type", "date", "id", "sort_date", "file", "headline", "subhead")
NOT_IN_CORE = ("board", "glossary", "chat")
WEEKLY_FIELDS = ("title", "summary", "risks")


def slim_reports(reports):
    """원문은 reports/**/*.html 에 있으므로 목록 필드만 남긴다."""
    return [{k: r[k] for k in REPORT_FIELDS if k in r} for r in (reports or [])]


def _public_stock(stock):
    """채팅 근거는 stock 조각에 있으므로 뺀다. 채팅에서만 나온 종목의 목표가는 싣지 않기로 했다(2026-08-23)."""
    hidden = ("chat", "targets") if stock.get("chat_only") else ("chat",)
    return {k: v for k, v in stock.items() if k not in hidden}


def build_core(data):
    core = {k: v for k, v in data.items() if k not in NOT_IN_CORE}
    news = data.get("whats_new")
    return {**core, "reports": slim_reports(data.get("reports")), "stocks": [_public_stock(s) for s in data.get("stocks") or []],
            "whats_new": {k: v for k, v in news.items() if k != "new_targets"} if news else None}


def split_payload(data):
    """→ {청크 이름: 내용}. 이름은 서비스워커(sw.js KB_RE)가 알아보는 소문자 영문이어야 한다."""
    board = data["board"]
    shards = {f"stock{letter}": detail for letter, detail in board["stocks"].items()}
    return {"core": build_core(data), "glossary": data.get("glossary") or [], "today": board["today"], **shards,
            "quotes": board["quotes"], "trend": board["trend"], "find": board["find"], "findold": board["findold"], "quiz": board["quiz"]}


def _ai_view(digest, latest):
    """오늘 화면에 붙일 AI 요약. 기준일이 최신 리포트와 다르면 싣지 않는다 — 지난 요약을 오늘 것처럼 보이지 않게."""
    daily, weekly = digest.get("daily") or {}, digest.get("digest") or {}
    fresh_week = weekly and (digest.get("range") or "").endswith(f"~{latest}")
    return {**({"daily": daily["lines"]} if daily.get("date") == latest and daily.get("lines") else {}),
            **({"weekly": {k: weekly[k] for k in WEEKLY_FIELDS if weekly.get(k)}} if fresh_week else {})}


def _stock_with_ai(name, detail, reasons, neutral):
    why = reasons.get(name)
    return {**detail, "news": [n for n in detail["news"] if n["u"] not in neutral], **({"why": why} if why else {})}


def attach_ai(data, digest):
    """AI 요약·종목 이유를 화면 데이터에 붙이고, 투자와 무관하다고 분류된 뉴스를 뺀다. 요약이 없으면 그대로."""
    if not digest:
        return data
    board, latest = data["board"], (data.get("build") or {}).get("to") or ""
    reasons = digest.get("stock_reasons") or {}
    neutral = {u for u, flag in (digest.get("news_flags") or {}).items() if flag == "neutral"}
    stocks = {s: {n: _stock_with_ai(n, d, reasons, neutral) for n, d in shard.items()} for s, shard in board["stocks"].items()}
    return {**data, "ai_digest": digest,
            "board": {**board, "stocks": stocks, "today": {**board["today"], "ai": _ai_view(digest, latest)}}}
