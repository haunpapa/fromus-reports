# -*- coding: utf-8 -*-
"""끊김 검사 — 리포트에는 있는데 허브가 못 읽는 상태를 빌드가 스스로 알린다.

2026-07~12 에 수급·일정이 다섯 달 넘게 멈춰 있었는데도 빌드가 매일 성공으로 끝난 일이 있었다. 하루 빠진 것은 원문에 없었을 수 있어
경고로, 며칠 이어지면 형식이 바뀐 것으로 보고 실패로 본다.
"""
import datetime

FAIL_RUN = 3                    # 연속 이만큼 비면 끊긴 것으로 본다
STALE_CARD_DAYS = 7
STALE_SECTOR_DAYS = 10
CHART_SHARE = 0.8                # 시세표에 있는 종목 가운데 그래프 자료가 이보다 적으면 원본을 의심한다
REPORT_GAP_DAYS = 5
CHAT_GAP_DAYS = 7
FEEDS = (("flow", "투자자별 수급"), ("actions", "할 일·하지 말 것"), ("quiz", "복습 퀴즈"), ("headline", "핵심 한 줄"),
         ("next", "다가오는 일정"))


def _p(level, key, msg):
    return {"level": level, "key": key, "msg": msg}


def _gap(a, b):
    return (datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days


def _feed_problems(coverage):
    out = []
    for key, label in FEEDS:
        run = next((n for n, c in enumerate(reversed(coverage)) if c[key]), len(coverage))
        if run:
            days = f"{coverage[-run]['id']}부터 {run}일" if run > 1 else coverage[-1]["id"]
            out.append(_p("fail" if run >= min(FAIL_RUN, len(coverage)) else "warn", key, f"{label}: 최신 리포트에서 읽지 못했습니다 ({days})"))
    return out


def _screen_problems(board, latest):
    today, out = board["today"], []
    if not [e for e in today["agenda"]["events"] if (e.get("end") or e["date"]) > latest]:
        out.append(_p("fail", "agenda", f"다가오는 일정이 없습니다 (리포트 {latest} 기준)"))
    cards = [r["d"] for shard in board["stocks"].values() for s in shard.values() for r in s["rows"] if r["k"] == "card"]
    if not cards or _gap(latest, max(cards)) > STALE_CARD_DAYS:
        out.append(_p("fail", "stocks", f"종목 카드 기록이 {max(cards) if cards else '한 번도 없음'} 이후로 없습니다"))
    if not board["find"] or board["find"][0]["d"] < latest:
        out.append(_p("fail", "find", "찾기 색인에 최신 리포트가 없습니다"))
    return out


def _trend_problems(trend, latest):
    out = []
    if not trend["views"] or trend["views"][0]["d"] < latest:
        out.append(_p("warn", "views", f"대표님 관점이 {trend['views'][0]['d'] if trend['views'] else '한 번도 없음'}에서 멈춰 있습니다"))
    last = max((s["last"] for s in trend["sectors"]), default="")
    if not last or _gap(latest, last) > STALE_SECTOR_DAYS:
        out.append(_p("fail", "sectors", f"섹터 카드가 {last or '한 번도 없음'} 이후로 없습니다 — 카드 제목 형식이 바뀌었는지 확인하세요"))
    return out


def _chart_problems(board):
    details = {n: d for shard in board["stocks"].values() for n, d in shard.items()}
    listed = [n for n in details if n in board["quotes"]["kr"]]
    drawn = sum("px" in details[n] for n in listed)
    return [_p("warn", "charts", f"주가 그래프 자료가 국내 {len(listed)}종목 가운데 {drawn}종목뿐입니다")] if drawn < len(listed) * CHART_SHARE else []


def _outside_problems(board, latest, today):
    out, quotes = [], board["quotes"]
    if not quotes["kr"] or not quotes.get("listed") or quotes["asof"]["date"] < latest:
        out.append(_p("warn", "quotes", f"국내 시세가 리포트보다 오래됐거나 비어 있습니다 (기준일 {quotes['asof']['date'] or '없음'}, 종목 {quotes.get('listed', 0)}개)"))
    if quotes["kr"] and sum(bool(pct) for _, pct in quotes["kr"].values()) * 2 < len(quotes["kr"]):
        out.append(_p("fail", "quotes_pct", "국내 종목 대부분의 등락률이 비었거나 0% 입니다 — 시세 원본의 항목 이름이 바뀌었는지 확인하세요"))
    if not quotes["us"]:
        out.append(_p("warn", "quotes_us", "해외 시세를 받지 못했습니다"))
    if board.get("ai_date") != latest:
        out.append(_p("warn", "ai", f"AI 요약이 {latest} 분이 아닙니다 (있는 것: {board.get('ai_date') or '없음'}) — API 크레딧을 확인하세요"))
    chat_to = board["today"].get("chat_to")
    if chat_to and _gap(latest, chat_to) > CHAT_GAP_DAYS:
        out.append(_p("warn", "chat", f"채팅 자료가 {chat_to}에서 멈춰 있습니다"))
    if _gap(today.isoformat(), latest) > REPORT_GAP_DAYS:
        out.append(_p("warn", "report", f"최신 데일리가 {latest}입니다"))
    return out


def check(board, build, today):
    """→ [{level: fail|warn, key, msg}]. fail 이 하나라도 있으면 워크플로를 실패로 끝낸다."""
    errors = build.get("parse_errors") or []
    parse = [_p("fail", "parse", f"읽지 못한 리포트 {len(errors)}개: {', '.join(errors[:5])}")] if errors else []
    if not board["coverage"]:
        return [*parse, _p("fail", "report", "데일리 리포트가 하나도 없습니다")]
    latest = board["coverage"][-1]["id"]
    return [*parse, *_feed_problems(board["coverage"]), *_screen_problems(board, latest), *_trend_problems(board["trend"], latest),
            *_chart_problems(board), *_outside_problems(board, latest, today)]


def to_markdown(problems):
    if not problems:
        return "### 데이터 상태\n\n이상 없음\n"
    rows = "\n".join(f"| {'❌ 실패' if p['level'] == 'fail' else '⚠️ 경고'} | {p['msg']} |" for p in problems)
    return f"### 데이터 상태\n\n| 구분 | 내용 |\n|---|---|\n{rows}\n"
