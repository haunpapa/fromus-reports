# -*- coding: utf-8 -*-
"""리포트 원문 → 수급·퀴즈·종목 등락. parse_report 가 부른다. 읽지 못한 값은 버린다(추정하지 않는다)."""
import re
from html import unescape

MINUS = "−–-"                       # 리포트는 U+2212 를 쓴다
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
SPOT_WHO = ("외국인", "기관", "개인")
JO = 10000                          # 1조 = 10,000억


def _t(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el is not None else ""


def headline_lines(el):
    """표지 제목을 <br> 마다 나눈 줄 목록. 원본 요소는 건드리지 않는다."""
    if el is None:
        return []
    parts = re.split(r"<br\s*/?>(?:</br>)?", el.decode_contents())
    lines = (re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", p))).strip() for p in parts)
    return [x for x in lines if x]


def _signed(text, magnitude):
    return -magnitude if text.strip()[:1] in MINUS else magnitude


def parse_amount(text, unit):
    """'−2조2,875억' · '+9,417억' · '−1.53'(unit='조') → 억원 정수. 값에 적힌 단위가 헤더 단위보다 우선한다."""
    s = (text or "").replace(",", "").strip()
    jo, eok = re.search(r"([\d.]+)\s*조", s), re.search(r"([\d.]+)\s*억", s)
    if jo or eok:
        return _signed(s, round((float(jo.group(1)) if jo else 0) * JO + (float(eok.group(1)) if eok else 0)))
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m or unit not in ("조", "억"):
        return None
    return _signed(s, round(float(m.group(0)) * (JO if unit == "조" else 1)))


def _header_units(head):
    """헤더 → (기본 단위, 코스닥 단위). '단위: 조원(코스닥은 억원)' 처럼 시장마다 다른 날이 있다."""
    m = re.search(r"단위\s*:?\s*(조|억)원?(?:\s*\(\s*코스닥은\s*(조|억))?", head)
    return (m.group(1), m.group(2) or m.group(1)) if m else ("", "")


def _header_source(head):
    """'단위: 억원 · 두 시장 동일 눈금 · 철이Bot 15:42 잠정' → '철이Bot 15:42 잠정'."""
    parts = [p.strip() for p in re.sub(r"[◀▶]|순매도|순매수", " ", head).split("·")]
    return " · ".join(p for p in parts if p and not re.search(r"단위|눈금|빨강|파랑|투자주체|^현물$|^코스[피닥]$", p))


def _market_of(group, head):
    g = group or ""
    if "선물" in g:
        return "KOSPI200 선물"
    m = re.fullmatch(r"(KOSPI|KOSDAQ|코스피|코스닥)(?:\s*현물)?", g.strip())
    if m:
        return {"코스피": "KOSPI", "코스닥": "KOSDAQ"}.get(m.group(1), m.group(1))
    if g and not re.search(r"\d", g):            # 'KOSPI 기관 안쪽' 같은 세부 분해 — 3주체 표에 섞지 않는다
        return ""
    return "KOSDAQ" if "코스닥" in head and "코스피" not in head else "KOSPI" if "코스피" in head else ""


def parse_flow(soup):
    """투자자별 순매수 그림(.flow) → {unit_note, source, rows:[{market, who, amt(억원)}]}. 없으면 None."""
    box = soup.select_one(".flow")
    if box is None:
        return None
    head = _t(box.select_one(".flow-h"))
    base, kosdaq = _header_units(head)
    rows, group = [], ""
    for el in box.select(".flow-group, .flow-row"):
        if "flow-group" in (el.get("class") or []):
            group = _t(el)
            continue
        market, who = _market_of(group, head), _t(el.select_one(".flow-name"))
        amt = parse_amount(_t(el.select_one(".flow-val")), kosdaq if market == "KOSDAQ" else base)
        if market and who in SPOT_WHO and amt is not None:
            rows.append({"market": market, "who": who, "amt": amt})
    return {"source": _header_source(head), "rows": rows} if rows else None


def _strip_mark(text):
    return re.sub(rf"^[{CIRCLED}]\s*", "", text)


def _quiz_answer(options, exp):
    marked = [i for i, o in enumerate(options) if o.get("data-ok") == "1"]
    if len(marked) == 1:
        return marked[0]
    m = re.search(rf"정답[은:]?\s*([{CIRCLED}])", exp)
    idx = CIRCLED.index(m.group(1)) if m else -1
    return idx if 0 <= idx < len(options) else None


def parse_quiz(soup):
    """복습 퀴즈(.quiz) → [{topic, q, choices, answer(0부터), exp}]. 정답을 알 수 없는 문항은 버린다."""
    out = []
    for box in soup.select(".quiz"):
        options, exp = box.select(".quiz-opt"), _t(box.select_one(".quiz-exp"))
        question, answer = _t(box.select_one(".quiz-q")), _quiz_answer(options, exp)
        if not question or len(options) < 2 or answer is None:
            continue
        topic = re.sub(r"^Q\d+\s*·\s*|\s*\(섹션[^)]*\)\s*$", "", _t(box.select_one(".quiz-kicker")))
        out.append({"topic": topic, "q": question, "choices": [_strip_mark(_t(o)) for o in options], "answer": answer,
                    "exp": re.sub(rf"^정답[은:]?\s*[{CIRCLED}]\s*(?:(?:이에|예)요)?[\s.,!—·-]*", "", exp)})
    return out


def parse_tickers(soup):
    """상단 시세 줄(.ticker-item)에서 '이름(18일) ▲4.60%' 꼴의 종목 등락만. 값이 <b>로 적힌 지수·환율은 제외."""
    out, seen = [], set()
    for el in soup.select(".ticker-item"):
        if el.select_one("b"):
            continue
        m = re.fullmatch(r"(.+?)\s*(?:\(([^)]*)\))?\s*([▲▼])\s*([\d.]+)\s*%", _t(el))
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        pct = float(m.group(4))
        out.append({"name": m.group(1), "pct": -pct if m.group(3) == "▼" else pct, "asof": m.group(2) or ""})
    return out
