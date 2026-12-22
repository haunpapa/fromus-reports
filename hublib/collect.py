# -*- coding: utf-8 -*-
"""collect 단계 — 리포트 파싱·집계·시세·채팅 병합·화면 데이터 조립 → knowledge_base.json.

무거운 단계다(bs4·yfinance·네트워크). 부가 데이터(검증·달라진 것·시세)는 실패해도 빌드를 멈추지 않고 이유를 build 에 남긴다.
"""
import datetime
import json
import os
import sys
import traceback

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = 3
CHAT_FILE = "chat_kb.json"


def load_chat():
    """chat_kb.json (cwd 우선, 없으면 리포 루트). 없거나 깨졌으면 None."""
    path = next((p for p in (CHAT_FILE, os.path.join(REPO_ROOT, CHAT_FILE)) if os.path.exists(p)), None)
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"[ERROR] {path} 를 읽지 못했습니다 — {e}", file=sys.stderr)
        return None


def _with_note(data, **notes):
    return {**data, "build": {**(data.get("build") or {}), **notes}}


def _merge_target(data):
    """merge_hub.merge 는 받은 dict 를 직접 고친다 — 고치는 자리만 복사해 넘겨, 도중에 실패해도 원본이 온전하게 한다."""
    return {**data, "stocks": [dict(s) for s in data.get("stocks") or []], "glossary": list(data.get("glossary") or []),
            "build": dict(data.get("build") or {})}


def merge_chat(data, chat):
    """채팅 자산을 종목·섹터 집계에 병합한다(AI 요약·달라진 것·외부 도구가 읽는다). 실패하면 병합 전 데이터."""
    if not chat:
        return data
    try:
        from merge_hub import merge
        merged, added = merge(_merge_target(data), chat)
        print(f"채팅 병합 — 종목 +{added}")
        return merged
    except Exception as e:
        print(f"[ERROR] 채팅 병합 실패 — 병합 없이 진행: {e}", file=sys.stderr)
        traceback.print_exc()
        return _with_note(data, chat_merge_error=str(e))


def add_verify(data):
    """채팅 콜 검증. **cwd 의 chat_kb.json 만 본다** — 시세를 받으므로 임시 폴더에서 도는 테스트가 실제 파일을 집으면 안 된다."""
    if os.environ.get("VERIFY_SKIP") in ("1", "true", "TRUE", "yes") or not os.path.exists(CHAT_FILE):
        return {**data, "verify": None}
    try:
        from hublib.verify import build_verify
        with open(CHAT_FILE, encoding="utf-8") as f:
            out = build_verify(chat_kb=json.load(f), report_stocks=data.get("stocks"))
        if out and out.get("enabled"):
            print(f"검증 레이어 — {out['meta']['calls']}콜 / {out['meta']['stocks']}종목")
        return {**data, "verify": out}
    except Exception as e:
        print(f"[WARN] 검증 레이어 생략 — {e}", file=sys.stderr)
        return _with_note({**data, "verify": None}, verify_error=str(e))


def add_whats_new(data):
    """전일 요약 대비 변화. 첫 빌드·실패는 None."""
    try:
        from hublib.whatsnew import SUMMARY_PATH, diff, load_summary, save_summary, summarize
        prev, cur = load_summary(SUMMARY_PATH), summarize(data)
        out = diff(prev, data)
        if out is None and prev and prev.get("to") == cur["to"]:
            out = prev.get("last_diff")                      # 같은 날 다시 빌드하면 그날 첫 변화를 유지한다
        if prev is None or prev.get("to") != cur["to"]:
            save_summary(SUMMARY_PATH, {**cur, "last_diff": out})
        return {**data, "whats_new": out}
    except Exception as e:
        print(f"[WARN] 달라진 것 생략 — {e}", file=sys.stderr)
        return _with_note({**data, "whats_new": None}, whats_new_error=str(e))


def check_schema(data):
    """최소 스키마 검증. 최상위 키가 빠지면 빌드를 멈춘다."""
    from hublib.schema import validate
    problems = validate(data)
    if not problems:
        return data
    print(f"[WARN] 스키마 문제 {len(problems)}건: " + " | ".join(problems[:10]), file=sys.stderr)
    if any("누락" in p and "[" not in p for p in problems):
        sys.exit("knowledge_base 최상위 키 누락 — 빌드 중단")
    return _with_note(data, schema_warnings=problems[:50])


def parse_reports(files, src):
    """→ (리포트 레코드 날짜순, 읽지 못한 파일 목록)."""
    from hublib.cache import ParseCache
    from hublib.parse import parse_report
    cache, reports, errors = ParseCache(), [], []             # 파일 sha1 기준 증분 캐시 — 바뀐 리포트만 다시 읽는다
    for path in files:
        rel = os.path.relpath(path, src).replace(os.sep, "/")
        try:
            record = cache.get_or_parse(path, parse_report)
            datetime.date.fromisoformat(record["sort_date"])          # 제목 날짜 오타('13월')는 여기서 걸러 나머지를 살린다
            reports.append({**record, "file": rel})
        except Exception as e:
            print(f"  ✗ {rel}  ({e!r})", file=sys.stderr)
            errors.append(rel)
    cache.save()
    print(f"리포트 {len(reports)}개를 읽었습니다" + (f" · 실패 {len(errors)}개" if errors else ""))
    return sorted(reports, key=lambda r: r["sort_date"]), errors


def _build_meta(reports, agg, errors):
    from hublib.config import STOCK_ALIASES, _fmt_kst
    daily = [r for r in reports if r["type"] == "daily"]
    ends = [r["date"] for r in daily] or [r["id"] for r in reports]
    return {"schema": SCHEMA, "generated": _fmt_kst(), "timezone": "Asia/Seoul", "timezone_label": "한국시간(KST)",
            "reports": len(reports), "daily": len(daily), "weekly": len(reports) - len(daily),
            "from": ends[0], "to": ends[-1],
            "recent_from": agg.get("recent_from", ""), "recent_reports": agg.get("recent_reports", 0),
            "aliases": {k.lower(): v for k, v in STOCK_ALIASES.items()}, "parse_errors": errors}


def fetch_quotes(snap, chat, book):
    """snap: krx.snapshot(). 기준일은 시세 파일 자신의 날짜다 — 지수는 하루 늦게 올라와 어제 날짜가 적힌다."""
    from hublib import krx, quotes
    from hublib.config import _now_kst
    if os.environ.get("QUOTES_SKIP") == "1":
        return quotes.build_quotes(quotes.EMPTY, quotes.EMPTY, {}, book)
    now = _now_kst()
    listing = {"rows": snap["rows"], "asof": quotes.as_of(snap["date"], krx.is_settled(snap, now))}
    return quotes.build_quotes(listing, quotes.fetch_etfs(now), quotes.fetch_foreign(quotes.foreign_tickers(chat), now), book)


def add_charts(board, snap, chat, book, since, now):
    """종목 기록에 주가 그래프 자료를 붙인다. 실패하면 그래프 없이 — 글 기록은 그대로 보여 준다."""
    from hublib.board import with_charts
    from hublib.charts import fetch_charts
    names = [s["n"] for s in board["today"]["stocks"]]
    try:
        charts = fetch_charts(names, snap, board["quotes"], chat, book, since, now)
    except Exception as e:
        print(f"[WARN] 주가 그래프 자료를 만들지 못했습니다 — {e!r}", file=sys.stderr)
        traceback.print_exc()
        charts = {}
    print(f"주가 그래프 — 종목 {len(charts)}/{len(names)}")
    return with_charts(board, charts)


def make_trend(reports, agg, book, now):
    """흐름 화면 자료. 실패하면 빈 자료로 두어 나머지 화면은 배포하고, 끊김 검사(sectors)가 실패로 알리게 한다."""
    from hublib import trend
    try:
        return trend.build_trend(reports, agg, book, now)
    except Exception as e:
        print(f"[WARN] 흐름 화면 자료를 만들지 못했습니다 — {e!r}", file=sys.stderr)
        traceback.print_exc()
        return {"window": 0, "months": [], "asof": "", "sectors": [], "indices": [], "principles": [], "views": []}


def build_screens(reports, chat, quotes, book, meta, agg, snap):
    """화면별 데이터 — 오늘·종목·찾기·일정·복습(board) + 흐름(trend) + 주가 그래프."""
    from hublib.board import build_board
    from hublib.config import _now_kst
    now = _now_kst()
    board = {**build_board(reports, chat, quotes, book, meta), "trend": make_trend(reports, agg, book, now)}
    first = min((r["sort_date"] for r in reports if r["type"] == "daily"), default="")
    return add_charts(board, snap, chat, book, first, now)


def collect(src=".", files=None, json_out="knowledge_base.json"):
    from hublib.aggregate import aggregate
    from hublib.krx import snapshot
    from hublib.momentum import enrich_market_momentum, fetch_index_series
    from hublib.parse import discover
    from hublib.stocknames import NameBook

    files = files or discover(src)
    if not files:
        sys.exit(f"리포트를 찾지 못했습니다 (src={src}). 파일명 규칙을 확인하세요.")
    reports, errors = parse_reports(files, src)
    if not reports:
        sys.exit("읽을 수 있는 리포트가 없습니다.")
    chat = load_chat()
    snap = snapshot()
    book = NameBook([r["name"] for r in snap["rows"]], (chat or {}).get("stocks") or ())
    agg = aggregate(reports, resolve=book.resolve)
    index = fetch_index_series(reports)                       # 야후 지수로 리포트 추출값을 덮는다
    agg = {**agg, "series": {**agg["series"], **index}}
    meta = {**_build_meta(reports, agg, errors), "index_source": "yfinance" if index else "report",
            "market_momentum": enrich_market_momentum(agg, agg["series"])}
    data = merge_chat({"build": meta, "reports": reports, "ai_digest": None, **agg}, chat)
    data = add_whats_new(add_verify(data))
    quotes = fetch_quotes(snap, chat, book)
    data = check_schema({**data, "board": build_screens(reports, chat, quotes, book, meta, agg, snap)})
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    board = data["board"]
    print(f"→ {json_out} ({os.path.getsize(json_out) / 1e6:.1f} MB) · 종목 {len(board['today']['stocks'])} · 찾기 {len(board['find']) + len(board['findold'])}"
          f" · 일정 {len(board['today']['agenda']['events'])} · 퀴즈 {len(board['quiz'])} · 시세 국내 {len(quotes['kr'])}({quotes['asof']['date'] or '날짜 모름'})/ETF {len(quotes['etf'])}/해외 {len(quotes['us'])}")
    return data
