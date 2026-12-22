# -*- coding: utf-8 -*-
"""종목 화면의 시세표 — 거래소 스냅샷(국내·ETF)과 해외 종가. 값마다 기준일을 함께 싣는다."""
import json

ETF_URL = "https://finance.naver.com/api/sise/etfItemList.nhn"
ETF_CLOCK = "069500"                       # KODEX 200 — 일봉의 마지막 날짜로 ETF 시세가 며칠 자인지 안다
EMPTY = {"asof": {"date": "", "intraday": None}, "rows": []}
# 채팅 사전에 티커가 비어 있거나 리포트에만 나오는 해외 종목·자산
FIXED_TICKERS = {"아이온큐": "IONQ", "리게티": "RGTI", "디웨이브": "QBTS", "키옥시아": "285A.T", "어드반테스트": "6857.T",
                 "ARM": "ARM", "IBM": "IBM", "TMC": "TMC", "델": "DELL", "레딧": "RDDT", "마벨": "MRVL", "블룸에너지": "BE",
                 "알버말": "ALB", "코닝": "GLW", "비트코인": "BTC-USD", "이더리움": "ETH-USD", "원유/유가": "CL=F",
                 "금(Gold)": "GC=F", "구리(Copper)": "HG=F"}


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


def last_changes(history):
    """{이름: [(날짜, 종가), …]} → {이름: [종가, 전일 대비 %, 날짜]}. 이틀 치가 없으면 싣지 않는다."""
    out = {}
    for name, points in history.items():
        if len(points) >= 2 and points[-2][1]:
            (_, prev), (day, close) = points[-2:]
            out[name] = [round(close, 2), round((close / prev - 1) * 100, 2), day]
    return out


def _download(tickers):
    """야후 일봉 7일치 → {티커: [(날짜, 종가)]}."""
    import yfinance as yf
    df = yf.download(sorted(set(tickers)), period="7d", interval="1d", group_by="ticker", auto_adjust=False,
                     progress=False, threads=True)
    closes = df.xs("Close", axis=1, level=1)
    return {t: [(i.date().isoformat(), float(v)) for i, v in closes[t].dropna().items()] for t in closes.columns}


def fetch_foreign(tickers, download=_download):
    """해외 시세. 실패하면 빈 표 — 화면은 리포트에 적힌 등락으로 대신한다."""
    try:
        by_ticker = download(list(tickers.values()))
    except Exception as e:
        print(f"[WARN] 해외 시세를 받지 못했습니다 — {repr(e)[:120]}")
        return {}
    changes = last_changes({n: by_ticker.get(t) or [] for n, t in tickers.items()})
    return {n: [*v, currency(tickers[n])] for n, v in changes.items()}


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


def build_quotes(listing, etfs, foreign, book):
    """listing·etfs: {asof, rows} → {asof, listed: 거래소 종목 수, kr:{이름:[종가,등락률]}, etf_asof, etf:{…}, us:{이름:[종가,등락률,날짜,통화]}}."""
    hub_name = {book.quote_key(n): n for n in book.known}
    kr = {n: v for n, v in ((hub_name.get(r["name"], r["name"]), _row(r)) for r in listing["rows"]) if v}
    etf = {r["name"]: v for r in etfs["rows"] if (v := _row(r))}
    return {"asof": listing["asof"] if kr else EMPTY["asof"], "listed": len(kr), "kr": kr,
            "etf_asof": etfs["asof"], "etf": etf, "us": foreign}
