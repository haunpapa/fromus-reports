# -*- coding: utf-8 -*-
"""리포트의 종목 칸에 적힌 글자 → 확정된 종목명.

칸에는 종목 말고도 업종('기계·장비')·주체('투신')·지수가 섞여 적힌다. 거래소 상장 목록에 있거나 이미 아는 이름이면 확정하고,
모르는 이름(해외·상장폐지)은 등락률이 붙어 있고 라벨 사전에 걸리지 않을 때만 받아들인다.
"""
import json
import os
import re

from hublib.config import ETF_BRANDS, STOCK_ALIASES, STOCK_STOPWORDS

NAMES_PATH = os.path.join(os.path.dirname(__file__), "krx_names.json")   # 거래소 조회가 실패한 날의 대체 목록
PREFIX_MIN = 4

# 거래소 공식명 → 허브 표기. 허브는 회원이 부르는 이름을 쓴다.
OFFICIAL_TO_HUB = {"NAVER": "네이버", "LS ELECTRIC": "LS일렉트릭", "LIG디펜스앤에어로스페이스": "LIG넥스원",
                   "NC": "엔씨소프트"}
ALIASES = {**STOCK_ALIASES, "삼성sds": "삼성에스디에스", "ls일렉": "LS일렉트릭", "jyp": "JYP Ent.", "nh증권": "NH투자증권",
           "lig디펜스앤에어로": "LIG넥스원", "한화에어로": "한화에어로스페이스", "엔씨": "엔씨소프트", "두산에너": "두산에너빌리티",
           "엘지전자": "LG전자", "포스코": "POSCO홀딩스", "알파벳": "구글", "tsla": "테슬라", "alb": "알버말",
           "lgcns": "LG씨엔에스", "skt": "SK텔레콤", "hdc현산": "HDC현대산업개발", "신한금융": "신한지주",
           "hd현대重": "HD현대중공업", "주성eng": "주성엔지니어링", "주성엔지": "주성엔지니어링",
           "hd한국조선": "HD한국조선해양", "hd현대일렉": "HD현대일렉트릭", "sk이노": "SK이노베이션", "우리금융": "우리금융지주",
           "하나금융": "하나금융지주", "나라스페이스테크": "나라스페이스테크놀로지", "레인보우로보": "레인보우로보틱스"}
FOREIGN = ("ARM", "IBM", "TMC", "델", "레딧", "마벨", "블룸에너지", "스페이스X", "알버말", "어드반테스트", "코닝")   # 등락률 없이도 적히는 해외 종목

_LABEL_WORDS = STOCK_STOPWORDS | {
    "북미", "남미", "아시아", "신흥국", "증권", "기계", "장비", "전기", "전자", "부품", "섬유", "의류", "종이", "목재", "금속", "비금속",
    "의료", "정밀기기", "오락", "문화", "출판", "제조", "서비스", "보안", "게임", "화장품", "여행", "항공", "해운", "물류", "지주",
    "투신", "연기금", "사모", "기관", "외국인", "개인", "금융투자", "기타법인", "은행", "보험", "국채", "금리", "환율", "유가", "금", "은",
    "나스닥", "다우", "러셀", "필라델피아", "선물", "현물", "인버스", "레버리지", "곱버스", "상승", "하락", "보합", "합계", "평균", "코인",
    "항셍", "닛케이", "중형주", "소형주", "전일", "비철", "에너지", "소재", "필수소비재", "건강관리", "우주태양광", "미래에셋", "WTI"}
_LABEL_RE = re.compile(r"업종|지수|섹터|테마|종목|관련|밸류체인|펀드|투자자|순매[수도]|거래대금|선물|원/달러|환율|국채|S&P|KOSPI|KOSDAQ|VIX|코스[피닥]"
                       r"|필라델피아|나스닥|다우존스|ETN|채권|분기|실적|수출|수입|시장|전체|\d+일|\d+월|\d+개|[?!…:]", re.I)
_DERIVATIVE = re.compile(r"인버스|레버리지|곱버스|ETN|ETF|선물|계열|\dX", re.I)          # 원래 종목이 아니라 그 파생상품·계열을 가리키는 말
_BUYER = re.compile(r"^(투신|연기금|사모(?:펀드)?|외인|외국인|기관)\s*:?\s+|^(투신|연기금|사모(?:펀드)?|외인|외국인|기관)\s*:\s*")
_SIGN = r"[+\-−–▲▼±]"
_CHANGE = re.compile(rf"{_SIGN}\s*\d[\d,.]*\s*%")
_TAIL = re.compile(rf"\s*(?:{_SIGN}\s*\d|\d[\d,.]*\s*(?:%|조|억|만|원|주|배|달러)|[↑↓➚➘]).*$")
_SPLIT = re.compile(r"\s*[·,/&]\s*")


def pct_of(annotation):
    """주석에서 등락률만. 부호가 없으면('비중 12%') 등락이 아니다."""
    m = re.search(rf"({_SIGN})\s*(\d[\d,.]*)\s*%", annotation or "")
    if not m or m.group(1) == "±":
        return None
    value = float(m.group(2).replace(",", "").rstrip("."))
    return -value if m.group(1) in "-−–▼" else value


def _clean(raw):
    """순위번호·[태그]·괄호·등락을 떼어 (이름 부분, 주석)으로 나눈다."""
    s = re.sub(r"\s+", " ", raw or "").strip()
    s = re.sub(r"^(?:[①-⑳]|\d{1,2}[.)])\s*", "", s)
    tag = re.match(r"^(\[[^\]]+\])\s*", s)
    s = s[tag.end():] if tag else s
    parens = re.findall(r"\([^)]*\)", s)
    s = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", s)).strip()
    tail = _TAIL.search(s) if not re.match(r"^\S+\s*$", s) or _CHANGE.search(s) else None
    head, change = (s[:tail.start()].strip(), s[tail.start():].strip()) if tail and tail.start() else (s, "")
    buyer = _BUYER.match(head)
    head = head[buyer.end():] if buyer else head
    return head.rstrip(" ,·"), " ".join(x for x in [change, *parens, tag.group(1) if tag else ""] if x).strip()


def _etf(head):
    """ETF 는 상품명을 그대로 쓴다. 브랜드만 있거나('KODEX 2,284억') 말줄임된 것은 버린다."""
    brand = next((b for b in ETF_BRANDS if head.upper().startswith(b + " ")), None)
    if not brand:
        return None
    product = re.sub(r"\s+(?:\d{1,3}(?:,\d{3})+|\d+\.\d+|관련|ETF)$", "", head[len(brand):].strip())
    ok = product == "200" or (re.search(r"[A-Za-z가-힣]", product) and not re.search(r"[…]|·\s", product))
    return f"{brand} {product}" if ok else ""


def load_fallback_names(path=NAMES_PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)["names"]
    except (OSError, ValueError, KeyError) as e:
        print(f"[WARN] 종목명 대체 목록을 읽지 못했습니다 — {e!r}")
        return []


class NameBook:
    """listing: 거래소 상장 종목명, extra: 채팅에서 이미 쓰는 종목명. fallback=False 는 시험용."""

    def __init__(self, listing, extra=(), fallback=True):
        official = set(listing or []) | (set(load_fallback_names()) if fallback else set())
        hub_of = {n: OFFICIAL_TO_HUB.get(n, re.sub(r"\(Reg\.S\)$", "", n)) for n in official | set(OFFICIAL_TO_HUB)}
        self._official = {h: o for o, h in hub_of.items() if h != o}
        self.known = set(hub_of.values()) | set(extra) | set(ALIASES.values()) | set(FOREIGN)
        self._by_key = {self._key(n): n for n in self.known}
        self._by_key.update({self._key(o): h for o, h in hub_of.items()})
        self._by_key.update({self._key(a): n for a, n in ALIASES.items()})
        self._etf_names = {}                                      # 띄어쓰기만 다른 ETF 는 처음 나온 표기로 모은다

    @staticmethod
    def _key(name):
        return re.sub(r"\s+", "", name).lower()

    def quote_key(self, name):
        """시세표에서 찾을 이름."""
        return self._official.get(name, name)

    def canonical(self, name):
        """정확히 아는 이름이거나, 한 종목만 가리키는 줄임말이면 확정된 이름. 아니면 ''."""
        key = self._key(name)
        if name in _LABEL_WORDS or not key:
            return ""
        if key in self._by_key:
            return self._by_key[key]
        if len(key) < PREFIX_MIN:
            return ""
        hits = {n for k, n in self._by_key.items() if k.startswith(key) and not re.search(r"(우|우B|\d우B?)$", n)}
        return hits.pop() if len(hits) == 1 else ""

    def _longest_known(self, head):
        """'삼성전자 HBM4E' → ('삼성전자', 'HBM4E'). 이름에 공백이 있는 종목('JYP Ent.')을 먼저 맞춰 본다."""
        words = head.split(" ")
        for n in range(len(words), 0, -1):
            name = self.canonical(" ".join(words[:n]))
            if name:
                return name, " ".join(words[n:])
        return "", ""

    def _looks_like_stock(self, head, annotation):
        return (pct_of(annotation) is not None and 2 <= len(head) <= 20 and " " not in head and not head[0].isdigit()
                and head not in _LABEL_WORDS and not _LABEL_RE.search(head) and not _SPLIT.search(head))

    def resolve(self, raw):
        """종목 칸 하나 → [(종목명, 주석)]. 종목이 아니면 []."""
        head, ann = _clean(raw)
        if not head or "원/달러" in head:
            return []
        etf = _etf(head)
        if etf is not None:
            return [(self._etf_names.setdefault(self._key(etf), etf), ann)] if etf else []
        parts = [p for p in _SPLIT.split(head) if p]
        found = [n for n in (self._longest_known(p)[0] for p in parts) if n] if len(parts) > 1 and not self.canonical(head) else []
        if len(found) > 1:
            return [(n, ann) for n in dict.fromkeys(found)]
        name, extra = self._longest_known(head)
        if name:
            return [] if _DERIVATIVE.search(extra) else [(name, " ".join(x for x in (extra, ann) if x))]
        if found:
            return [(found[0], ann)]
        return [(head, ann)] if self._looks_like_stock(head, ann) else []
