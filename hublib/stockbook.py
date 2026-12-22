# -*- coding: utf-8 -*-
"""종목별 기록 — 리포트 섹터 카드·본문·채팅 의견을 종목 하나 아래 날짜순으로 모은다.

행: {d 날짜, k card|text|chat, t 제목, x 내용, id 리포트, by 말한 사람, p 등락률}. 색인은 부트에, 상세는 조각(SHARDS)으로 나눠 싣는다.
"""
import collections
import datetime
import re

from hublib.config import SECTOR_THEME, STOCK_ALIASES, TITLE_THEME, is_supply_card
from hublib.parse import sector_theme
from hublib.stocknames import pct_of
from hublib.textkit import around, clip, flat, person

SHARDS = "abcdefgh"
TEXT_MAX, CHAT_MAX, LINE_MAX = 240, 320, 90
NEWS_KEEP = 30
RECENT_DAYS = 30
PEER_DAYS, PEERS_KEEP = 90, 6
LINE_DAYS = 14                   # 이 안에 나온 종목만 색인에 한 줄 소식을 싣는다(부트 크기)
BOT = "김병철(봇)"
OPINIONS = ("view", "position")
# 일상어와 같은 종목명 — 본문에서는 찾지 않고, 종목 칸에 적혔을 때만 인정한다
COMMON_WORDS = {"대상", "레이", "전방", "신원", "동양", "대원", "국보", "유니온", "진도", "서연", "화신", "선진", "한창", "나무가", "소프트센",
                "이루온", "사람인", "더존", "아이콘", "국동", "보락", "우진", "대유", "태양", "한국", "두산", "한화", "카페24", "원",
                "디아이", "성안", "미래산업", "남성", "세방", "조비", "코리아나", "머니무브", "모나리자", "TP", "SHD"}
THEMES = {theme for _, theme in SECTOR_THEME + TITLE_THEME}
_TITLE_PARTS = re.compile(r"[·/&+,]")
SPOKEN = {"하이닉스": "SK하이닉스", "엔솔": "LG에너지솔루션", "알파벳": "구글", "포스코홀딩스": "POSCO홀딩스", "유가": "원유/유가",
          "금값": "금(Gold)", "삼성SDS": "삼성에스디에스", "한화에어로": "한화에어로스페이스", "레인보우로보": "레인보우로보틱스", "두산에너빌": "두산에너빌리티"}
_PARTICLE = (r"(?=$|[^가-힣A-Za-z0-9]|[은는이가을를의도와과로에만]|까지|보다|부터|처럼|이나|나 |랑|한테|마저|조차|였|이었|입니|예요|이에|주가|주식|실적"
             r"|株|측|등[ ,이의은을])")
_CREDIT = re.compile(r"네이버\s*(뉴스|카페|블로그|프리미엄|증권|페이|지도)|naver\.(com|me)", re.I)


def shard_of(name):
    return SHARDS[sum(ord(c) for c in name) % len(SHARDS)]


def _body_pattern(names, proven, book):
    """본문에서 찾을 이름 → (정규식, 표기→종목명). 긴 이름을 먼저 맞춘다.

    두 글자 이름은 일상어와 겹치기 쉬워, 종목 칸·채팅 사전에 나온 적이 있는 것(proven)만 찾는다.
    """
    forms = {re.sub(r"\(.*\)$", "", n): n for n in names if "/" not in n and " " not in n and book.canonical(n) == n}
    spoken = {f: n for f, n in forms.items() if f not in COMMON_WORDS and len(f) >= (2 if n in proven else 3)}
    aliases = {**{a: n for a, n in STOCK_ALIASES.items() if len(a) >= 3 and re.search("[가-힣]", a)}, **SPOKEN}
    spoken.update({a: n for a, n in aliases.items() if n in names and a not in spoken})
    alt = "|".join(re.escape(s) for s in sorted(spoken, key=len, reverse=True))
    return (re.compile(rf"(?<![가-힣A-Za-z0-9])({alt}){_PARTICLE}") if alt else None), spoken


def _segments(r):
    """리포트 본문을 (제목, 내용, 말한 사람) 조각으로."""
    for t in r.get("timeline") or []:
        yield t.get("title", ""), t.get("desc", ""), ""
    for i in r.get("insights") or []:
        if i.get("quote"):
            yield i.get("name", ""), i["quote"], i.get("name", "")
        for k in i.get("key_messages") or []:
            yield k.get("title", ""), k.get("desc", ""), i.get("name", "")
        for b in i.get("bullets") or []:
            yield i.get("name", ""), b.get("text", ""), i.get("name", "")
    for a in r.get("actions") or []:
        yield {"do": "할 일", "dont": "하지 말 것", "watch": "지켜볼 것"}.get(a.get("kind"), "체크리스트"), a.get("text", ""), ""
    for n in r.get("next") or []:
        yield n.get("title", ""), n.get("desc", ""), ""
    for g in r.get("readings") or []:
        yield g.get("title", ""), g.get("body", ""), ""


def _card_rows(r, book):
    for sec in r.get("sectors") or []:
        for raw in sec.get("stocks") or []:
            got = book.resolve(raw)
            for name, ann in got:
                pct = pct_of(ann) if len(got) == 1 else None
                yield name, {"d": r["sort_date"], "id": r["id"], "k": "card", "t": sec["name"], "x": clip(sec.get("note"), TEXT_MAX),
                             **({"p": pct} if pct is not None else {}), **({"a": ann} if ann and pct is None else {})}


def _text_rows(r, pattern, spoken):
    if pattern is None:
        return
    for title, desc, by in _segments(r):
        title, desc = flat(title), flat(desc)
        seen = set()
        for where, m in [(title, m) for m in pattern.finditer(title)] + [(desc, m) for m in pattern.finditer(desc)]:
            name = spoken[m.group(1)]
            if name in seen or (name == "네이버" and _CREDIT.match(where, m.start())):
                continue
            seen.add(name)
            text = around(desc, m.start(), m.end(), TEXT_MAX) if where is desc and where is not title else clip(desc, TEXT_MAX)
            yield name, {"d": r["sort_date"], "id": r["id"], "k": "text", "t": clip(title, 80), "x": text, **({"by": by} if by else {})}


def _chat_rows(name, mentions, spoken):
    """채팅 의견만(봇·자료 공유 제외). 같은 글이 여러 조각으로 온 것은 한 번만."""
    forms = [s for s, n in spoken.items() if n == name] or [name]
    seen = set()
    for m in sorted(mentions, key=lambda m: m.get("date") or "", reverse=True):
        text = flat(m.get("full") or m.get("snippet"))
        key = (m.get("date"), text[:60])
        if m.get("type") not in OPINIONS or m.get("sharer") == BOT or not m.get("date") or key in seen:
            continue
        if name == "네이버" and "네이버" not in _CREDIT.sub("", text):
            continue
        seen.add(key)
        at = min((p for p in (text.find(f) for f in forms) if p >= 0), default=-1)
        yield {"d": m["date"], "k": "chat", "by": person(m.get("sharer")),
               "x": around(text, at, at + 1, CHAT_MAX) if at >= 0 else clip(text, CHAT_MAX)}


def _news(items):
    out, seen = [], set()
    for n in sorted(items or [], key=lambda n: n.get("date") or "", reverse=True):
        url = (n.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")) or url in seen or not n.get("title"):
            continue
        seen.add(url)
        out.append({"d": n.get("date") or "", "t": clip(n["title"], 110), "o": n.get("outlet") or "", "u": url})
    return out[:NEWS_KEEP]


def _collect_rows(reports, chat, book):
    rows, cards = collections.defaultdict(list), {}
    for r in reports:
        cards[r["id"]] = list(_card_rows(r, book))
        for name, row in cards[r["id"]]:
            rows[name].append(row)
    chat_stocks = chat.get("stocks") or {}
    proven = set(rows) | set(chat_stocks)
    pattern, spoken = _body_pattern(proven | book.known, proven, book)
    for r in reports:
        on_card = {name for name, _ in cards[r["id"]]}
        for name, row in _text_rows(r, pattern, spoken):
            if name in on_card and row["k"] == "text" and not row["x"]:
                continue
            rows[name].append(row)
    for name, s in chat_stocks.items():
        rows[name].extend(_chat_rows(name, s.get("mentions") or [], spoken))
    return {n: v for n, v in rows.items() if v}


def _order(row):
    return row["d"], {"card": 2, "text": 1, "chat": 0}[row["k"]]


def _latest_pct(rows, name, tickers):
    """가장 최근 등락 [값, 리포트 날짜, (해외 기준일)]. 카드와 상단 시세 줄 가운데 새것."""
    card = next(([r["p"], r["d"]] for r in rows if "p" in r), None)
    tick = tickers.get(name)
    if tick and (not card or tick[1] >= card[1]):
        return tick
    return card


def _latest_tickers(reports, book):
    out = {}
    for r in sorted(reports, key=lambda r: r["sort_date"]):
        for t in r.get("tickers") or []:
            name = book.canonical(t["name"])
            if name:
                out[name] = [t["pct"], r["sort_date"], *([t["asof"]] if t["asof"] else [])]
    return out


def _line(name, rows):
    """목록에 보일 한 줄 → (글, 날짜). 종목 이름이 실제로 나온 문장을 고르고, 없으면 최근 기록의 제목과 내용."""
    for row in rows:
        at = row["x"].find(name)
        if at >= 0:
            head = f"{row['by']}: " if row["k"] == "chat" and row.get("by") else ""
            return head + around(row["x"], at, at + len(name), LINE_MAX - len(head)), row["d"]
    top = rows[0]
    return clip(": ".join(x for x in (top.get("by") or top.get("t"), top["x"]) if x), LINE_MAX), top["d"]


def _index_row(name, rows, pct, latest):
    since = lambda days: (latest - datetime.timedelta(days=days)).isoformat()
    top, fresh = rows[0], [r for r in rows if r["d"] >= since(LINE_DAYS)]
    line, day = _line(name, fresh) if fresh else ("", "")
    return {"n": name, "d": top["d"], "c": len(rows), "r": sum(1 for r in rows if r["d"] >= since(RECENT_DAYS)),
            **({"p": pct} if pct else {}), **({"x": line} if line else {}), **({"xd": day} if day and day != top["d"] else {})}


def sector_themes(title):
    """카드 제목 → 섹터 목록. '자동차 · 로봇' 처럼 여럿을 적은 제목은 부분마다 읽는다. 순매수 상위·약세 종목 카드는 서로 관계없는 종목이라 빈 목록."""
    if is_supply_card(title):
        return []
    return list(dict.fromkeys(t for part in _TITLE_PARTS.split(title) if (t := sector_theme(part)) in THEMES))


def _peers(rows, latest):
    """{종목: [[함께 나온 종목, 횟수]]} — 최근 PEER_DAYS 일 동안 같은 카드에 두 번 이상 나온 것."""
    since = (latest - datetime.timedelta(days=PEER_DAYS)).isoformat()
    cards = collections.defaultdict(set)
    for name, own in rows.items():
        for r in own:
            if r["k"] == "card" and r["d"] >= since and sector_themes(r["t"]):
                cards[(r["id"], r["t"])].add(name)
    pairs = collections.defaultdict(collections.Counter)
    for names in cards.values():
        for name in names:
            pairs[name].update(names - {name})
    return {n: [[p, k] for p, k in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:PEERS_KEEP] if k > 1] for n, c in pairs.items()}


def _sectors(rows):
    """여러 섹터를 묶은 카드로는 이 종목이 어느 쪽인지 알 수 없다 — 한 섹터만 다룬 카드가 있으면 그것만 센다."""
    named = [t for r in rows if r["k"] == "card" and (t := sector_themes(r["t"]))]
    themes = collections.Counter(t for ts in [n for n in named if len(n) == 1] or named for t in ts)
    return [t for t, _ in themes.most_common(4)]


def build_stockbook(reports, chat, book):
    """→ {index:[{n,d,c,r,p,x,xd}], detail:{이름:{rows,news,sectors}}}. 색인은 최근 한 달에 많이 나온 순."""
    rows = {n: sorted(v, key=_order, reverse=True) for n, v in _collect_rows(reports, chat, book).items()}
    if not rows:
        return {"index": [], "detail": {}}
    latest = datetime.date.fromisoformat(max(v[0]["d"] for v in rows.values()))
    tickers = _latest_tickers(reports, book)
    index = [_index_row(n, v, _latest_pct(v, n, tickers), latest) for n, v in rows.items()]
    chat_stocks = chat.get("stocks") or {}
    peers = _peers(rows, latest)
    detail = {n: {"rows": v, "news": _news((chat_stocks.get(n) or {}).get("news")), "sectors": _sectors(v), "peers": peers.get(n) or []} for n, v in rows.items()}
    return {"index": sorted(index, key=lambda s: (-s["r"], -s["c"], s["n"])), "detail": detail}
