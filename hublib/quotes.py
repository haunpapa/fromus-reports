# -*- coding: utf-8 -*-
"""종목 화면의 시세표 — 거래소 스냅샷(국내·ETF)과 해외 일봉. 값마다 기준일과 장중 여부를 함께 싣는다."""
import datetime
import json
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

ETF_URL = "https://finance.naver.com/api/sise/etfItemList.nhn"
ETF_CLOCK = "069500"                       # KODEX 200 — 일봉의 마지막 날짜로 ETF 시세가 며칠 자인지 안다
EMPTY = {"asof": {"date": "", "intraday": None}, "rows": []}
# 채팅 사전에 티커가 비어 있거나 리포트에만 나오는 해외 종목·자산
FIXED_TICKERS = {"아이온큐": "IONQ", "리게티": "RGTI", "디웨이브": "QBTS", "키옥시아": "285A.T", "어드반테스트": "6857.T",
                 "ARM": "ARM", "IBM": "IBM", "TMC": "TMC", "델": "DELL", "레딧": "RDDT", "마벨": "MRVL", "블룸에너지": "BE",
                 "알버말": "ALB", "코닝": "GLW", "비트코인": "BTC-USD", "이더리움": "ETH-USD", "원유/유가": "CL=F",
                 "금(Gold)": "GC=F", "구리(Copper)": "HG=F"}

# 티커 끝 → 그 시장의 하루가 끝나는 현지 시각. 선물은 일봉이 정산가로 바뀌는 때를 알 수 없어 야후가 적은 하루의 끝(자정)까지 장중으로 본다
US_SESSION = ("America/New_York", datetime.timedelta(hours=16))
SESSIONS = {".T": ("Asia/Tokyo", datetime.timedelta(hours=15, minutes=30)), "-USD": ("UTC", datetime.timedelta(hours=24)),
            "=F": ("America/New_York", datetime.timedelta(hours=24))}
SETTLE_DELAY = datetime.timedelta(minutes=30)      # 마감 동시호가와 지연 시세가 일봉에 들어올 때까지


def as_of(date, settled):
    """시세 기준일. settled: 마감 뒤 값이면 True, 장중 값이면 False, 확인하지 못했으면 None(날짜만 적는다)."""
    return {"date": date or "", "intraday": None if settled is None or not date else not settled}


def _row(r):
    close, pct = r.get("close") or 0, r.get("change_1d")
    return [round(close), None if pct is None else round(pct, 2)] if close > 0 else None


def foreign_tickers(chat):
    """해외 종목명 → 야후 티커."""
    listed = {n: s["ticker"] for n, s in ((chat or {}).get("stocks") or {}).items() if s.get("market") == "US" and s.get("ticker")}
    return {**listed, **FIXED_TICKERS}


def currency(ticker):
    return "¥" if ticker.endswith(".T") else "$"


def is_closed(ticker, day, now):
    """그 시장의 day 거래가 끝났는가. 야후 일봉은 장이 열려 있는 동안 그날 줄에 현재가를 넣는다."""
    zone, end = next((s for suffix, s in SESSIONS.items() if ticker.endswith(suffix)), US_SESSION)
    midnight = datetime.datetime.combine(datetime.date.fromisoformat(day), datetime.time(), ZoneInfo(zone))
    return now >= midnight + end + SETTLE_DELAY


def last_change(h):
    """_history 결과 → [가격, 전일 대비 %, 날짜]. 값이 없으면 None, 바로 전날 값이 비었으면 등락률만 비운다."""
    bars, latest = dict(h["bars"]), h["latest"]
    if latest and bars.get(latest[0]) is None:
        bars = {**bars, latest[0]: latest[1]}                    # 자정이 지나면 야후가 그날 줄을 비워 보낸다
    days = sorted(bars)
    while days and bars[days[-1]] is None:
        days = days[:-1]
    if not days:
        return None
    price, prev = bars[days[-1]], h["prev"] or (bars[days[-2]] if len(days) > 1 else None)
    return [round(price, 2), round((price / prev - 1) * 100, 2) if prev else None, days[-1]]


def _history(ticker):
    """야후 응답 → {bars: [(날짜, 종가 또는 None)], latest: (마지막 거래 날짜, 값), prev: 전일 종가}. 실패하면 None.

    선물의 지난 일봉은 만기 월물이고 오늘 줄은 다음 월물이라 서로 견줄 수 없다. 하루 치로 받으면 같은 월물의 전일 종가(prev)가 함께 온다.
    """
    import yfinance as yf
    future = ticker.endswith("=F")
    try:
        source = yf.Ticker(ticker)
        closes = source.history(period="1d" if future else "7d", interval="1d", auto_adjust=False)["Close"]
        meta = source.get_history_metadata() or {}
        price, at = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
        return {"bars": [(i.date().isoformat(), None if v != v else float(v)) for i, v in closes.items()],
                "latest": (at.date().isoformat(), float(price)) if price and hasattr(at, "date") else None,
                "prev": meta.get("chartPreviousClose") if future else None}
    except Exception as e:
        print(f"[WARN] {ticker} 해외 시세를 받지 못했습니다 — {repr(e)[:100]}")
        return None


def _download(tickers):
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(tickers, pool.map(_history, tickers)))


def fetch_foreign(tickers, now, download=_download):
    """해외 시세 → {이름: [가격, 등락률, 날짜, 통화, 장중인가]}. 실패하면 빈 표 — 화면은 리포트에 적힌 등락으로 대신한다."""
    try:
        by_ticker = download(sorted(set(tickers.values())))
    except Exception as e:
        print(f"[WARN] 해외 시세를 받지 못했습니다 — {repr(e)[:120]}")
        return {}
    changes = {n: c for n, t in tickers.items() if (h := by_ticker.get(t)) and (c := last_change(h))}
    return {n: [*c, currency(tickers[n]), not is_closed(tickers[n], c[2], now)] for n, c in changes.items()}


def fetch_etfs(now):
    """국내 ETF 시세 → {asof, rows: [{name, close, change_1d}]}. 빌드한 순간의 값이라 날짜를 따로 갖는다. 실패하면 빈 표."""
    from hublib import krx
    from hublib.momentum import _safe_float
    try:
        items = json.loads(krx.fetch_text(ETF_URL, "cp949"))["result"]["etfItemList"]
        day = max(krx.daily_bars(ETF_CLOCK), default="")
    except Exception as e:
        print(f"[WARN] ETF 시세를 받지 못했습니다 — {repr(e)[:120]}")
        return EMPTY
    rows = [{"name": str(r.get("itemname") or "").strip(), "close": _safe_float(r.get("nowVal")), "change_1d": _safe_float(r.get("changeRate"))} for r in items]
    return {"asof": as_of(day, day != now.date().isoformat() or now.time() >= krx.SETTLED_AT), "rows": [r for r in rows if r["name"]]}


def _hub_names(book):
    return {book.quote_key(n): n for n in book.known}


def listed_codes(rows, book):
    """거래소 종목 → {허브 종목명: 종목코드}."""
    hub_name = _hub_names(book)
    return {hub_name.get(r["name"], r["name"]): r["code"] for r in rows}


def build_quotes(listing, etfs, foreign, book):
    """listing·etfs: {asof, rows} → {asof, listed: 거래소 종목 수, kr:{이름:[종가,등락률]}, etf_asof, etf:{…}, us:{이름:[종가,등락률,날짜,통화,장중인가]}}."""
    hub_name = _hub_names(book)
    kr = {n: v for n, v in ((hub_name.get(r["name"], r["name"]), _row(r)) for r in listing["rows"]) if v}
    etf = {r["name"]: v for r in etfs["rows"] if (v := _row(r))}
    return {"asof": listing["asof"] if kr else EMPTY["asof"], "listed": len(kr), "kr": kr,
            "etf_asof": etfs["asof"], "etf": etf, "us": foreign}
