# -*- coding: utf-8 -*-
"""거래소 시세 스냅샷 — 값이 든 가장 최근 파일을 날짜와 함께 읽고, 그 값이 마감 뒤의 것인지 가린다.

원본은 FinanceDataReader 가 쓰는 공개 캐시다. 거래일마다 파일이 아침에 값 없이 만들어지고 오후·밤에 채워진다. 라이브러리로 받으면
며칠 자 값인지 알 수 없고 아침에는 빈 표가 오므로, 파일을 직접 읽고 라이브러리는 실패했을 때만 쓴다.
"""
import csv
import datetime
import functools
import io
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from hublib import momentum
from hublib.config import _today_kst

FILE_URL = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/krx/{}.csv"
BARS_URL = "https://fchart.stock.naver.com/sise.nhn?timeframe=day&count=30&requestType=0&symbol={}"
PRICES_URL = BARS_URL.replace("count=30", "count=300")      # 그래프용 — 한 해 남짓
LOOKBACK_DAYS = 14                        # 명절 연휴를 넘길 만큼
RATE_COLUMNS = ("ChangesRatio", "ChagesRatio", "ChangeRatio")      # 라이브러리 판마다 이름이 다르다
AFTER_HOURS_SHARE = 0.05                  # Close 가 공식 종가와 다른 종목이 이보다 많으면 시간외에 만든 파일
SETTLED_AT = datetime.time(15, 40)        # 정규장 마감 직후까지는 '장중'으로 본다
REFERENCE_STOCKS = 7                      # 마감 값인지 견줄 시가총액 상위 종목 수
TIMEOUT, RETRY_WAIT = 20, 2               # 초
MAX_FAILURES = 3                          # 이만큼의 날짜를 받지 못하면 원본이 내려간 것으로 본다


def fetch_text(url, encoding="utf-8-sig"):
    """주소의 글을 받는다. 실패하면 한 번 더 해 본다(404 는 바로 올린다). 제한 시간이 있어 응답 없는 서버에 빌드가 묶이지 않는다."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for retry_left in (True, False):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
                return r.read().decode(encoding, "replace")
        except Exception as e:
            if not retry_left or getattr(e, "code", None) == 404:
                raise
            time.sleep(RETRY_WAIT)


# ── 파일 읽기 ──

def _row(raw):
    """원본 한 줄(csv dict 또는 pandas Series) → 종목. 이름·코드가 없으면 None. 못 읽은 등락률은 0 이 아니라 None 이다."""
    num = momentum._safe_float
    name, code = str(raw.get("Name") or "").strip(), str(raw.get("Code") or "").strip().zfill(6)
    if not name or code == "000000":
        return None
    rates = [v for c in RATE_COLUMNS if (v := num(raw.get(c))) is not None]
    marcap, shares = num(raw.get("Marcap"), 0), num(raw.get("Stocks"), 0)
    return {"name": name, "code": code, "market": str(raw.get("Market") or "").strip(), "close": num(raw.get("Close")),
            "change_1d": rates[0] if rates else None, "changes": num(raw.get("Changes"), 0), "volume": num(raw.get("Volume"), 0),
            "amount": num(raw.get("Amount"), 0), "marcap": marcap, "official": float(round(marcap / shares)) if marcap and shares else None}


def _is_off(r):
    return bool(r["close"] and r["official"] and r["official"] != r["close"])


def _with_official_close(r):
    """시간외 가격을 공식 종가로 되돌린다. 전일 종가(가격 − 전일 대비)는 그대로라 등락률도 다시 구할 수 있다."""
    if not _is_off(r):
        return r
    prev = r["close"] - r["changes"]
    return {**r, "close": r["official"], "changes": r["official"] - prev, "change_1d": round((r["official"] / prev - 1) * 100, 2) if prev > 0 else None}


def _with_percentile(rows):
    """거래대금 분위(0~100)를 붙인다. 거래가 없던 종목에는 붙이지 않는다."""
    traded = sorted((r for r in rows if r["amount"]), key=lambda r: r["amount"])
    rank = {r["code"]: round(i / max(1, len(traded) - 1) * 100, 1) for i, r in enumerate(traded)}
    return [{**r, "amount_percentile": rank[r["code"]]} if r["code"] in rank else r for r in rows]


def _table(raws):
    """→ {rows, after_hours}. 마감 뒤에 만든 파일은 Close 에 시간외 가격이 든 날이 있어, 시가총액 ÷ 주식수(공식 종가)로 바로잡는다."""
    rows = [r for raw in raws if (r := _row(raw))]
    after_hours = sum(map(_is_off, rows)) > len(rows) * AFTER_HOURS_SHARE
    return {"rows": _with_percentile([_with_official_close(r) for r in rows] if after_hours else rows), "after_hours": after_hours}


def parse(text):
    return _table(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def download(day):
    """그 날짜의 파일. 없으면(휴장일 등) None, 그 밖의 오류는 그대로 올린다."""
    try:
        return fetch_text(FILE_URL.format(day))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def find_snapshot(today, fetch):
    """오늘부터 거슬러 올라가 값이 채워진 첫 파일 → {date, rows, after_hours}. 하루를 받지 못하면 그 전날로 넘어간다(날짜를 함께 적는다)."""
    failures = 0
    for back in range(LOOKBACK_DAYS):
        day = (today - datetime.timedelta(days=back)).isoformat()
        try:
            text = fetch(day)
        except Exception as e:
            failures += 1
            if failures >= MAX_FAILURES:
                raise
            print(f"[WARN] {day} 거래소 시세 파일을 받지 못해 그 전날을 봅니다 — {repr(e)[:120]}")
            continue
        table = parse(text) if text else {"rows": []}
        if sum(bool(r["close"]) for r in table["rows"]) * 2 > len(table["rows"]):
            return {"date": day, **table}
    return {"date": "", "rows": [], "after_hours": False}


def _from_library():
    """파일을 직접 받지 못한 날 — 종목 이름이라도 있어야 하므로 라이브러리로 받는다. 며칠 자인지 몰라 날짜는 비운다."""
    try:
        df = momentum._ensure_finance_datareader().StockListing("KRX")
        return {"date": "", **_table(raw for _, raw in df.iterrows())}
    except Exception as e:
        print(f"ℹ️ KRX 종목 목록 조회 실패 — 시장 모멘텀 생략 ({repr(e)[:120]})")
        return {"date": "", "rows": [], "after_hours": False}


@functools.lru_cache(maxsize=1)           # 한 빌드에서 한 번만 받는다 — momentum·verify·시세표가 공유한다 (호출자는 읽기 전용)
def snapshot():
    try:
        found = find_snapshot(_today_kst(), download)
        if found["rows"]:
            return found
        print(f"[WARN] 최근 {LOOKBACK_DAYS}일 안에 값이 든 거래소 시세 파일이 없습니다 — 라이브러리로 받습니다")
    except Exception as e:
        print(f"[WARN] 거래소 시세 파일을 받지 못해 라이브러리로 받습니다 — {repr(e)[:120]}")
    return _from_library()


# ── 마감 값인가 ──

def daily_bars(code):
    """네이버 일봉 → {날짜: 거래량}. 가격은 야간 거래까지 섞여 있어 쓰지 않는다."""
    bars = re.findall(r'data="(\d{4})(\d\d)(\d\d)\|(?:[^|"]*\|){4}(\d+)"', fetch_text(BARS_URL.format(code), "euc-kr"))
    return {f"{y}-{m}-{d}": float(volume) for y, m, d, volume in bars}


def has_ended(day, now):
    """국내 장이 끝난 날인가 (now: 한국 시각)."""
    today = now.date().isoformat()
    return day < today or (day == today and now.time() >= SETTLED_AT)


def daily_prices(code):
    """네이버 일봉 → [(날짜, 가격)]. 액면분할이 반영돼 있고 빠진 날이 없다. 야간 거래 가격이라 공식 종가와 조금 다르다(charts 가 맞춘다)."""
    bars = re.findall(r'data="(\d{4})(\d\d)(\d\d)\|(?:[^|"]*\|){3}(\d+)\|', fetch_text(PRICES_URL.format(code), "euc-kr"))
    return [(f"{y}-{m}-{d}", int(price)) for y, m, d, price in bars if int(price)]


def daily_volume(code, day):
    """그 종목의 그날 하루 거래량. 받지 못하면 None — is_settled 가 '모름'으로 답한다."""
    try:
        return daily_bars(code).get(day)
    except Exception as e:
        print(f"[WARN] {code} 일봉을 받지 못했습니다 — {repr(e)[:100]}")
        return None


def is_settled(snap, now, volume_of=daily_volume):
    """마감 뒤 값이면 True, 장중 값이면 False, 확인하지 못하면 None.

    파일은 14시대에도, 마감 직전에도 만들어진다. 시간외 가격이 들어 있거나, 거래량이 그날 최종 거래량까지 찼으면(그 뒤로 거래가
    없었다는 뜻이다) 마감 뒤 값이다.
    """
    day = snap["date"]
    if not day:
        return None
    if day == now.date().isoformat() and now.time() < SETTLED_AT:
        return False
    if snap["after_hours"]:
        return True
    top = sorted(snap["rows"], key=lambda r: -r["marcap"])[:REFERENCE_STOCKS]
    with ThreadPoolExecutor(max_workers=REFERENCE_STOCKS) as pool:
        full = list(pool.map(lambda r: volume_of(r["code"], day), top))
    votes = [r["volume"] >= v for r, v in zip(top, full) if v]
    return sum(votes) * 2 > len(votes) if votes else None
