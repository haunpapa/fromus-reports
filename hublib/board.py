# -*- coding: utf-8 -*-
"""허브 화면 데이터 조립 — 리포트·채팅·시세 → {today, stocks, quotes, find, findold, quiz, coverage}.

today 만 부트에 받는다. 화면이 날짜를 스스로 판단할 수 있도록 모든 값에 기준일을 붙인다.
"""
import re

from hublib.agenda import build_agenda
from hublib.finder import build_find, split_find
from hublib.stockbook import SHARDS, build_stockbook, shard_of
from hublib.stocknames import ALIASES

FLOW_DAYS = 20
COVERAGE_DAYS = 10
MARKETS = ("KOSPI", "KOSDAQ")
_INDEX_LABELS = (("코스피", re.compile(r"^(KOSPI\b.*코스피|코스피$|KOSPI$)")), ("코스닥", re.compile(r"^(KOSDAQ\b.*코스닥|코스닥$|KOSDAQ$)")),
                 ("원/달러", re.compile(r"^(원/달러|USD/KRW|원·달러)")))
_SECTION_REF = re.compile(r"\s*\(섹션\s*\d+[^)]*\)")        # 리포트 안에서만 뜻이 있는 위치 표시
REPORT_FIELDS = ("id", "type", "sort_date", "file", "headline")


def _split_action(text):
    """'행동 — 근거' → {t, why}."""
    head, _, why = _SECTION_REF.sub("", text or "").partition(" — ")
    return {"t": head.strip(), "why": why.strip()}


def report_indices(indicators):
    """리포트 상단 지표 가운데 코스피·코스닥·원/달러 → [{n, v, p, c}]."""
    out = []
    for name, pattern in _INDEX_LABELS:
        ind = next((i for i in indicators or [] if pattern.match(i.get("label") or "") and i.get("value")), None)
        if not ind:
            continue
        change = ind.get("change") or ""
        pct = re.search(r"([+\-−])\s*(\d+(?:\.\d+)?)\s*%", change)
        out.append({"n": name, "v": ind["value"], "p": (-1 if pct.group(1) in "-−" else 1) * float(pct.group(2)) if pct else None,
                    "c": "" if pct else change.split(" · ")[0].strip()})
    return out


def _report_view(r):
    acts = {k: [_split_action(a["text"]) for a in r.get("actions") or [] if a.get("kind") == k] for k in ("do", "dont", "watch")}
    return {**{k: r.get(k, "") for k in REPORT_FIELDS}, "weekday": r.get("weekday", ""), "subhead": r.get("subhead", ""),
            "lines": list(r.get("headline_lines") or []),
            "quote": {k: (r.get("quote") or {}).get(k, "") for k in ("text", "cite")},
            "actions": acts, "indices": report_indices(r.get("indicators"))}


def _flow_day(r):
    flow = r.get("flow") or {"rows": [], "source": ""}
    return {"d": r["sort_date"], "src": flow["source"],
            **{m: {x["who"]: x["amt"] for x in flow["rows"] if x["market"] == m} for m in MARKETS}}


def flow_streak(days, who="외국인", market="KOSPI"):
    """최근일부터 같은 방향으로 이어진 날 수. 표가 빈 날에서 멈춘다 — 건너뛰고 세면 연속이라고 말할 수 없다."""
    run = []
    for day in reversed(days):
        amt = (day.get(market) or {}).get(who)
        if not amt or (run and (amt > 0) != (run[0][1] > 0)):
            break
        run.append((day["d"], amt))
    return {"who": who, "days": len(run), "sum": sum(a for _, a in run), "since": run[-1][0], "to": run[0][0]} if run else None


def _flow_view(dailies):
    days = [_flow_day(r) for r in dailies[-FLOW_DAYS * 2:]]
    filled = [d for d in days if d["KOSPI"] or d["KOSDAQ"]]
    if not filled:
        return {"days": [], "streak": None, "asof": "", "source": ""}
    return {"days": days[-FLOW_DAYS:], "streak": flow_streak([d for d in days if d["d"] <= filled[-1]["d"]]),
            "asof": filled[-1]["d"], "source": filled[-1]["src"]}


def _aliases(index):
    """'하닉' → 'SK하이닉스'. 키는 소문자·공백 제거(화면의 norm 과 같은 규칙), 기록이 있는 종목만."""
    known = {s["n"] for s in index}
    return {re.sub(r"\s+", "", a.lower()): n for a, n in ALIASES.items() if n in known and a.lower() != n.lower()}


def _quiz(dailies):
    return [{"id": f"{r['id']}-{n}", "d": r["sort_date"], **q}
            for r in reversed(dailies) for n, q in enumerate(r.get("quiz") or [], 1)]


def _coverage(dailies):
    """최근 데일리마다 무엇이 추출됐는지 — 끊김 검사의 입력."""
    def one(r):
        kospi = [x for x in (r.get("flow") or {}).get("rows", []) if x["market"] == "KOSPI" and x["who"] == "외국인"]
        return {"id": r["id"], "flow": bool(kospi), "actions": len(r.get("actions") or []), "quiz": len(r.get("quiz") or []),
                "next": len(r.get("next") or []), "headline": bool(r.get("headline")),
                "cards": sum(len(s.get("stocks") or []) for s in r.get("sectors") or [])}
    return [one(r) for r in dailies[-COVERAGE_DAYS:]]


def build_board(reports, chat, quotes, book, build):
    """입력은 변경하지 않는다. book: stocknames.NameBook, quotes: quotes.build_quotes 결과."""
    ordered = sorted(reports, key=lambda r: r["sort_date"])
    dailies = [r for r in ordered if r["type"] == "daily"]
    latest = dailies[-1]["sort_date"] if dailies else ""
    stockbook = build_stockbook(ordered, chat or {}, book)
    recent, old = split_find(build_find(ordered, chat or {}), latest)
    quiz = _quiz(dailies)
    today = {"build": {k: build.get(k, "") for k in ("generated", "to", "from", "reports")},
             "chat_to": ((chat or {}).get("build") or {}).get("to", ""),
             "report": _report_view(dailies[-1]) if dailies else None,
             "flow": _flow_view(dailies), "agenda": build_agenda(ordered), "stocks": stockbook["index"],
             "aliases": _aliases(stockbook["index"]),
             "reports": [{k: r.get(k, "") for k in REPORT_FIELDS} for r in reversed(ordered)],
             "quotes_asof": quotes["asof"]}
    shards = {s: {n: v for n, v in stockbook["detail"].items() if shard_of(n) == s} for s in SHARDS}
    return {"today": today, "stocks": shards, "quotes": quotes, "find": recent, "findold": old, "quiz": quiz, "coverage": _coverage(dailies)}


def with_charts(board, charts):
    """종목 기록에 그래프 자료(px)를 붙인다."""
    return {**board, "stocks": {s: {n: {**d, "px": charts[n]} if n in charts else d for n, d in shard.items()} for s, shard in board["stocks"].items()}}
