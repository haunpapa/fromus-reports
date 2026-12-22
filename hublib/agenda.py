# -*- coding: utf-8 -*-
"""체크포인트 제목 → 날짜별 일정. '12/24(목) 미 조기 폐장 → 12/25(금) 한·미 휴장 → 1월 CES' 한 줄에 여러 날짜가 섞여 있다.

지난 일정을 숨기는 일은 화면(브라우저 날짜)이 한다 — 리포트가 없는 날 열어도 맞아야 하기 때문이다.
"""
import datetime
import re

LOOKBACK_DAYS = 30              # 이보다 오래된 리포트의 예고는 쓰지 않는다
MAX_AHEAD_DAYS = 200            # 연도 추정의 상한 — 이보다 먼 날짜는 잘못 읽은 것으로 본다
MAX_AHEAD_MONTHS = 6            # 연도 없는 '7월 CPI' 가 8월 리포트에 있으면 지난달 통계다 — 내년 7월이 아니다
MAX_AHEAD_BARE = 45             # 요일이 안 적힌 'M/D' 는 '3/4 분위' 같은 비율일 수 있어 가까운 날만 믿는다

_DAY = re.compile(r"(?P<until>~\s*)?(?:(?P<y>\d{4})년\s*)?(?<![\d/.])(?P<m>1[0-2]|[1-9])/(?P<d>3[01]|[12]\d|0?[1-9])(?![\d/%])"
                  r"(?:~(?:(?P<m2>\d{1,2})/)?(?P<d2>\d{1,2}))?\s*(?:\((?P<note>[^)]{1,12})\))?")
_MONTH = re.compile(r"^(?:(?P<y>\d{4})년\s*)?(?P<m>1[0-2]|[1-9])월(?=\s)\s*(?P<text>.+)$")
_SAME_DAY = re.compile(r"^(같은|\d{1,2}:\d{2}|오전|오후|아침|저녁|밤|새벽|약 \d+시간 뒤)")
_NOISE = re.compile(r"^(한국\s*시간|현지|현지\s*시간|한국|아침|오전|오후|저녁|밤|새벽)$")
_EDGE = " ·→,~—-"
_STOP = {"미국", "한국", "국내", "결과", "발표", "실적", "확정", "예상", "종료", "예정", "마감", "기준", "적용", "공개"}


def _mask_parens(s):
    """괄호 안 글자를 같은 길이의 공백으로 — 위치를 보존한 채 괄호 속 날짜를 무시한다. 날짜 바로 뒤 '(수)'는 남긴다."""
    return re.sub(r"(?<![\d])\([^()]*\)", lambda m: "\x00" * len(m.group(0)), s)


def _split_items(text):
    """' · ' 로 나누되 괄호 안의 구분점은 건드리지 않는다."""
    masked, out, start = re.sub(r"\([^()]*\)", lambda m: "\x00" * len(m.group(0)), text), [], 0
    for m in re.finditer(r" · ", masked):
        out.append(text[start:m.start()])
        start = m.end()
    return [p for p in (x.strip() for x in (*out, text[start:])) if p]


def _resolve(year, month, day, base, limit=MAX_AHEAD_DAYS):
    """월/일 → 날짜. 연도가 없으면 base 이후 가장 가까운 쪽(직전 한 달까지는 지난 일정으로 본다)."""
    for y in ([int(year)] if year else [base.year, base.year + 1]):
        try:
            d = datetime.date(y, int(month), int(day))
        except ValueError:
            continue                                         # 2/29 는 이듬해에만 있을 수 있다
        if year or d >= base - datetime.timedelta(days=LOOKBACK_DAYS):
            return d if (d - base).days <= limit else None
    return None


def _month_event(segment, base):
    m = _MONTH.match(segment)
    if not m:
        return None
    month = int(m.group("m"))
    if not m.group("y") and (month - base.month) % 12 > MAX_AHEAD_MONTHS:
        return None
    year = int(m.group("y")) if m.group("y") else base.year + (month < base.month)
    text = m.group("text").strip(_EDGE)
    if re.match(r"(초|중순|하순|말|중|안)\s", text):         # '1월 말 빅테크 실적' — 떼면 '말 빅테크 실적' 이 된다
        text = f"{month}월 {text}"
    return {"date": None, "end": None, "month": f"{year}-{month:02d}", "until": False, "text": text}


def _day_text(raw, base):
    """날짜 뒤 구간 → (그날 텍스트, 이어지는 월 단위 일정들). 화살표 뒤 날짜 없는 말은 그날 일이 아니므로 버린다."""
    head, *rest = [p.strip(_EDGE) for p in raw.split("→")]
    keep, months = [head], []
    for seg in rest:
        if _SAME_DAY.match(seg):
            keep.append(seg)
        elif _month_event(seg, base):
            months.append(_month_event(seg, base))
    return " · ".join(p for k in keep for p in _split_items(k) if not _NOISE.match(p)), months


def parse_title(title, base):
    """제목 하나 → [{date, end, month, until, text}]. date 와 month 중 하나만 채워진다."""
    s = re.sub(r"\s+", " ", title or "").strip()
    hits = [(m, _resolve(m.group("y"), m.group("m"), m.group("d"), base,
                         MAX_AHEAD_DAYS if m.group("note") or m.group("y") else MAX_AHEAD_BARE))
            for m in _DAY.finditer(_mask_parens(s))]
    hits = [(m, d) for m, d in hits if d]
    first = hits[0][0].start() if hits else len(s)
    out = [e for e in (_month_event(seg.strip(_EDGE), base) for seg in s[:first].split("→")) if e and e["text"]]
    for i, (m, day) in enumerate(hits):
        stop = hits[i + 1][0].start() if i + 1 < len(hits) else len(s)
        text, months = _day_text(s[m.end():stop], base)
        end = _resolve(m.group("y"), m.group("m2") or m.group("m"), m.group("d2"), base) if m.group("d2") else None
        if text:
            out.append({"date": day.isoformat(), "end": end.isoformat() if end and end > day else None, "month": None,
                        "until": bool(m.group("until")), "text": text})
        out.extend(months)
    return out


def _tokens(text):
    return {w for w in re.findall(r"[A-Za-z]{2,}|\d{3,}|[가-힣]{2,}", text) if w not in _STOP}


def _merge_items(newer, older):
    """최신 표현을 우선하고, 낱말이 하나도 겹치지 않는 옛 항목만 덧붙인다."""
    seen = set().union(*(_tokens(t) for t in newer)) if newer else set()
    return newer + [t for t in older if _tokens(t) and not (_tokens(t) & seen)]


def _collect(reports, latest):
    """리포트를 최신순으로 훑어 날짜·월별로 모은다."""
    days, months = {}, {}
    for r in sorted(reports, key=lambda r: r["sort_date"], reverse=True):
        base = datetime.date.fromisoformat(r["sort_date"])
        if (latest - base).days > LOOKBACK_DAYS:
            break
        for row in r.get("next") or []:
            for n, e in enumerate(parse_title(row.get("title"), base)):
                items = _split_items(e["text"])
                box, key = (days, e["date"]) if e["date"] else (months, e["month"])
                old = box.get(key)
                if old:
                    box[key] = {**old, "items": _merge_items(old["items"], items)}
                else:
                    box[key] = {"items": items, "id": r["id"], "end": e["end"], "until": e["until"],
                                "desc": row.get("desc", "") if n == 0 else ""}      # 설명은 제목 전체에 대한 것 — 첫 날짜에만
    return days, months


def build_agenda(reports):
    """최근 리포트의 체크포인트 → {events:[{date,end,until,items,desc,id}], months:[{month,items}], asof}."""
    dated = [r for r in reports if r.get("type") == "daily" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r.get("sort_date") or "")]
    if not dated:
        return {"events": [], "months": [], "asof": ""}
    asof = max(r["sort_date"] for r in dated)
    days, months = _collect(dated, datetime.date.fromisoformat(asof))
    events = [{"date": d, **v} for d, v in sorted(days.items()) if (v["end"] or d) >= asof]
    return {"events": events, "asof": asof,
            "months": [{"month": m, "items": v["items"]} for m, v in sorted(months.items()) if m > asof[:7]]}
