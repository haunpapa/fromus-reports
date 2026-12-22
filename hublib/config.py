# -*- coding: utf-8 -*-
"""프롬어스 허브 빌더 — 공통 상수·타소노미·시간 헬퍼."""
import datetime
import re


KST = datetime.timezone(datetime.timedelta(hours=9), "KST")

def _now_kst():
    return datetime.datetime.now(KST)

def _today_kst():
    return _now_kst().date()

def _fmt_kst(fmt="%Y-%m-%d %H:%M"):
    return _now_kst().strftime(fmt)

STOCK_ALIASES = {
    "하닉": "SK하이닉스", "에스케이하이닉스": "SK하이닉스", "sk하이닉스": "SK하이닉스",
    "삼전": "삼성전자", "삼성": "삼성전자",
    "엔비": "엔비디아", "엔비디아": "엔비디아", "nvda": "엔비디아",
    "ms": "마이크로소프트", "마소": "마이크로소프트", "마이크로소프트": "마이크로소프트",
    "두산e": "두산에너빌리티", "두산에너빌리티": "두산에너빌리티",
    "lg엔솔": "LG에너지솔루션", "엘지엔솔": "LG에너지솔루션", "lg에너지솔루션": "LG에너지솔루션",
    "모비스": "현대모비스", "현대차": "현대차", "현대자동차": "현대차",
    "팔란티어": "팔란티어", "오라클": "오라클", "테슬라": "테슬라",
    "마이크론": "마이크론", "샌디스크": "샌디스크", "키옥시아": "키옥시아",
    "네이버": "네이버", "기아": "기아",
    "lselectric": "LS일렉트릭", "ls일렉트릭": "LS일렉트릭",
}

STOCK_STOPWORDS = {
    "등", "외", "관련주", "부품주", "수혜주", "테마", "생태계", "공급망",
    "반도체", "바이오", "로봇", "소프트웨어", "우주항공", "2차전지", "이차전지",
    "양자컴퓨터", "증권주", "방산", "조선", "채권", "보험", "은행", "원전",
    "메모리", "HBM", "ESS", "AI", "ETF", "코스피", "코스닥",
    "자동차", "제약", "엔터", "은", "silver", "차전지", "헬스케어", "금융",
    "음식료", "화학", "철강", "건설", "유통", "운송",
}

STOCK_ALIASES.update({
    "micron": "마이크론", "sandisk": "샌디스크", "dell": "델", "d-wave": "디웨이브",
    "dwave": "디웨이브", "nvidia": "엔비디아", "tesla": "테슬라", "google": "구글",
    "oracle": "오라클", "palantir": "팔란티어",
})

STOCK_ALIASES.update({
    "포스코홀딩스": "POSCO홀딩스", "naver": "네이버", "ionq": "아이온큐",
    "rigetti": "리게티", "kai": "한국항공우주", "한올바이오파": "한올바이오파마",
})

STOCK_STOPWORDS.update({
    "IT서비스", "전기·전자", "운송장비·부품", "전력", "통신", "지수", "시장",
    "대만", "브라질", "한국", "미국", "중국", "일본", "유럽", "인도",
    "미국채", "휴머노이드", "대형주", "중소형주", "기타",
})

ETF_BRANDS = ("KODEX", "TIGER", "KBSTAR", "ARIRANG", "PLUS", "SOL", "ACE",
              "RISE", "KOSEF", "TIMEFOLIO", "HANARO", "KIWOOM", "WON")

SECTOR_THEME = [
    (("반도체", "hbm", "메모리", "dram", "nand", "d램", "파운드리", "소부장"), "반도체·메모리"),
    (("로봇", "로보", "피지컬", "휴머노이드"), "로봇·피지컬AI"),
    (("소프트웨어", "sw", "소프트"), "소프트웨어·AI"),
    (("바이오", "제약", "헬스", "인슐린"), "바이오·제약"),
    (("전력", "ess", "터빈", "원전", "에너빌"), "AI 전력·원전·ESS"),
    (("우주", "항공", "스페이스", "위성"), "우주항공·위성"),
    (("보험", "금리", "은행", "금융"), "금융·금리수혜"),
    (("이차전지", "2차전지", "배터리"), "2차전지"),
    (("자동차", "현대차", "모빌리티", "글로비스"), "자동차·현대차그룹"),
    (("증권",), "증권·자본시장"),
    (("양자",), "양자컴퓨터"),
    (("조선", "해양", "방산"), "조선·방산"),
    (("채권", "자산배분"), "채권·자산배분"),
    (("은(", "은銀", "안전자산", "원자재"), "원자재·안전자산"),
    (("삼성그룹", "삼성그룹 동반"), "삼성그룹"),
    (("화장품", "뷰티", "미용"), "화장품·뷰티"),
]

# 위에 없는 카드 제목을 나누는 낱말 — 제목에만 쓴다. '엔비디아'·'부품' 처럼 본문에 흔한 말이라 간접 언급 집계(THEME_KEYS)에는 넣지 않는다.
# 앞에서부터 맞춘다. 새 제목이 어느 섹터에도 안 들어가면 흐름 화면에서 빠지므로 여기에 한 단어를 더한다.
TITLE_THEME = [
    (("보안",), "보안"),
    (("리튬", "lg에너지솔루션"), "2차전지"),
    (("hlb", "의료ai", "의료 ai", "오가노이드", "진단키트"), "바이오·제약"),
    (("mlcc", "기판", "ccl", "핸드셋", "카메라모듈", "카메라 모듈", "마이크로led", "삼성전기", "부품"), "전자부품·기판"),
    (("ai 인프라", "데이터센터", "빅테크", "엔비디아", "amd", "광통신", "tpu", "ai 공급망", "ai 수익성", "ai 냉각", "앤트로픽"), "AI 인프라·빅테크"),
    (("건설", "철강", "강관", "시멘트", "부동산"), "건설·철강"),
    (("정유", "화학", "태양광", "핵융합", "연료전지", "에너지"), "에너지·화학"),
    (("인터넷", "naver", "it서비스", "it 서비스", "시스템통합"), "소프트웨어·AI"),
    (("희토류",), "원자재·안전자산"),
    (("주주환원", "가치주", "경기방어"), "주주환원·가치주"),
    (("백화점", "면세", "음식료", "카지노", "레저", "홈쇼핑", "유통주", "소비재"), "소비·유통"),
]

THEME_KEYS = {}

for _keys, _theme in SECTOR_THEME:
    THEME_KEYS.setdefault(_theme, _keys)

# 시황 코너 제목 판별 — 섹터·테마가 아닌 장세 요약 라벨(테마 랭킹에서 제외, 종목 출처는 '시황')
# 주의: SECTOR_THEME 키워드 매칭이 항상 우선이므로 "로봇 — 오늘의 주도 섹터" 같은 이름은 영향 없음
_MARKET_LABEL_WORDS = (
    "시총", "특징주", "오늘의", "급등", "급락", "강세", "약세",
    "순매수", "순매도", "수급", "주도주", "인버스", "레버리지",
    "방어주", "그림자", "빨간불",
    "외국인", "외인", "기관", "코스피", "코스닥", "장에서", "자금",
)

def is_market_label(name):
    n = (name or "")
    return any(w in n for w in _MARKET_LABEL_WORDS)


def is_supply_card(name):
    n = name or ""
    if "TOP" in n.upper():
        return True
    if any(k in n for k in ("투신", "연기금", "사모펀드", "기금")):
        return True
    if any(k in n for k in ("외인", "외국인", "기관")) and any(k in n for k in ("매수", "순매수")):
        return True
    return False

def supply_tag(name):
    n = name or ""
    who = ("외국인" if ("외인" in n or "외국인" in n) else
           "연기금" if "연기금" in n else "투신" if "투신" in n else
           "사모펀드" if "사모펀드" in n else "기관" if "기관" in n else "기관")
    where = "코스닥" if "코스닥" in n else "코스피" if "코스피" in n else ""
    return f"{who} 순매수{(' · ' + where) if where else ''}"

# 오버뷰 티커(.extra-market .ticker-item) 중 종목이 아닌 것 — 지수·금리·환율·원자재·코인·시장 통계.
# 2026-10~12 발행본의 티커 이름으로 맞춤. 새 지표 표기가 생기면 여기에 한 단어 추가.
# 환율은 '원·달러'·'원/100엔'처럼 통화 둘이 붙은 꼴을 모두 거른다('원'은 상장사 이름이기도 하다).
TICKER_NON_STOCK = re.compile(
    r"KOSPI|KOSDAQ|KRX|코스피|코스닥|선물|거래대금|USD|KRW|원/달러|달러\s*(?:인덱스|지수)|WTI|Brent|브렌트|"
    r"국고|국채|KTB|US\s*\d+Y|미\s*\d+년물|회사채|기준금리|나스닥|다우(?!기술|데이타)|S&P|러셀|필라|VIX|닛케이|(?<!컴퍼)니케이|"
    r"(?:원|엔|위안|유로|달러)\s*[·/]\s*(?:100\s*)?(?:원|엔|위안|유로|달러)|프로그램\s*(?:비)?차익|"
    r"항셍|상해|상하이|대만|DAX|보베스파|정제마진|비트코인|BTC|ETH|이더리움|장중|시가(?!스)|\d{1,2}:\d{2}",
    re.I)

def is_ticker_stock(name):
    """오버뷰 티커 이름이 종목(ETF 포함)인지 — 지수·금리·환율 등 시장 지표면 False."""
    n = (name or "").strip()
    is_etf = n.upper().startswith(tuple(f"{b} " for b in ETF_BRANDS))      # 'KODEX 코스닥150' — 지수 이름이 들어 있어도 종목이다
    return is_etf or (len(n) >= 2 and not TICKER_NON_STOCK.search(n))

# 시세 줄에 실린 것(티커 멘션)은 누가 이야기한 것이 아니다 — '언급 많은 순'·'급증'·'왜 언급됐나'는 아래 둘로 센다.
def talk_count(stock):
    return (stock.get("count") or 0) - (stock.get("ticker_count") or 0)

def talk_mentions(stock):
    return [m for m in stock.get("mentions") or [] if m.get("source") != "티커"]

# 리포트가 스스로 쓴 원칙 카운터 문장("'분할매수'는 누적 238회 강조(KB 12/2 집계 기준)") — 원칙 집계에서 제외.
# 넣으면 매일 자기 문장이 다시 세어져 카운터가 부푼다 (2026-12-04 점검: 분할매수 241회 중 43회가 자기 인용).
PRINCIPLE_SELF_REF = re.compile(r"누적\s*\d+\s*회|강조\s*\d+\s*회|\d+\s*회(?:째)?\s*강조|집계\s*기준")
_CLAUSE_SPLIT = re.compile(r"(?<=[.!?])\s+|\s+[—–]\s+")
_NAME_DASH, _NAME_DASH_MARK = " — ", "\x00"        # 원칙 이름 안의 줄표는 문장 경계가 아니다

def _mask_principle_names(text):
    for name, _, _ in PRINCIPLE_BUCKETS:
        text = text.replace(name, name.replace(_NAME_DASH, _NAME_DASH_MARK))
    return text

def strip_self_ref(text):
    """카운터 문장만 떼어 낸 본문. 체크리스트 한 줄('… 따라 사기 금지 — '추격매수 자제'는 누적 122회 …')에서
    앞쪽 실천 문장은 남기고 뒤쪽 카운터 절만 지운다 — 남은 문장에 원칙 키워드가 있으면 그대로 집계한다."""
    parts = [p.strip() for p in _CLAUSE_SPLIT.split(_mask_principle_names(text or ""))]
    kept = [p for p in parts if p and not PRINCIPLE_SELF_REF.search(p)]
    return _NAME_DASH.join(kept).replace(_NAME_DASH_MARK, _NAME_DASH)

# 출처별 이원 집계: 강조 = 섹션 03 발언·핵심메시지·주간전략 / 적용 = 체크리스트(섹션 06)
PRINCIPLE_EMPHASIS_SRC = ("대표님", "핵심메시지", "주간전략")
PRINCIPLE_APPLIED_SRC = ("체크리스트",)

PRINCIPLE_BUCKETS = [
    ("현금은 총알 — 변동성 대비 현금 비중 확보", "💵", ("총알", "현금 비중", "현금(", "현금은", "예비 총알", "현금 확보")),
    ("분할매수·적립 — 타이밍 대신 기계적 매수", "📈", ("분할매수", "분할 매수", "적립", "적립식", "분할 매도", "분할매도")),
    ("매도 없는 계좌 — 장기 종목 분리 보유", "🔒", ("매도 없는", "매도는 없는", "매도없는", "장기 투자", "장기로 들고")),
    ("순환매 대비 — 다음 차례 섹터 미리 준비", "🔁", ("순환매",)),
    ("쏠림 경계 — 대형주 양극화·투기성 주의", "⚖️", ("쏠림", "양극화", "투기성", "몰빵")),
    ("레버리지 자제 — 단일종목 레버리지 ETF 경계", "🚨", ("레버리지",)),
    ("추격매수 자제 — '남들 사니까' 매매 금지", "✋", ("추격매수", "추격 매수", "따라 들어가")),
    ("노후·연금 — 수익만큼 미래도 함께", "🌱", ("노후", "연금", "은퇴")),
]

WEEKDAY_KR = ["월", "화", "수", "목", "금", "토", "일"]
