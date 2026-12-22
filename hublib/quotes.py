# -*- coding: utf-8 -*-
"""종목 화면의 시세표 — 거래소 스냅샷(국내·ETF)과 해외 종가. 값마다 기준일을 함께 싣는다."""
import datetime

CLOSE_AT = datetime.time(15, 40)          # 정규장 마감 직후까지는 '장중'으로 본다
OPEN_AT = datetime.time(9, 0)
# 채팅 사전에 티커가 비어 있거나 리포트에만 나오는 해외 종목·자산
FIXED_TICKERS = {"아이온큐": "IONQ", "리게티": "RGTI", "디웨이브": "QBTS", "키옥시아": "285A.T", "어드반테스트": "6857.T",
                 "ARM": "ARM", "IBM": "IBM", "TMC": "TMC", "델": "DELL", "레딧": "RDDT", "마벨": "MRVL", "블룸에너지": "BE",
                 "알버말": "ALB", "코닝": "GLW", "비트코인": "BTC-USD", "이더리움": "ETH-USD", "원유/유가": "CL=F",
                 "금(Gold)": "GC=F", "구리(Copper)": "HG=F"}


def market_asof(last_trading_day, now):
    """시세 기준일. 거래일 장중에 빌드하면 종가가 아니라 그 시각의 값이다."""
    intraday = last_trading_day == now.date().isoformat() and OPEN_AT <= now.time() < CLOSE_AT
    return {"date": last_trading_day or "", "intraday": intraday}


def _row(r):
    close, pct = r.get("close") or 0, r.get("change_1d")
    return [round(close), round(pct or 0, 2)] if close > 0 else None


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


def fetch_etfs():
    """국내 ETF 스냅샷 [{name, close, change_1d}]. 실패하면 []."""
    try:
        from hublib.momentum import _ensure_finance_datareader, _safe_float
        df = _ensure_finance_datareader().StockListing("ETF/KR")
        return [{"name": str(r["Name"]).strip(), "close": _safe_float(r["Price"]), "change_1d": _safe_float(r["ChangeRate"], 0)}
                for _, r in df.iterrows()]
    except Exception as e:
        print(f"[WARN] ETF 시세를 받지 못했습니다 — {repr(e)[:120]}")
        return []


def build_quotes(listing, etfs, foreign, book, last_trading_day, now):
    """→ {asof, listed: 거래소 종목 수, kr:{이름:[종가,등락률]}, us:{이름:[종가,등락률,날짜,통화]}}."""
    hub_name = {book.quote_key(n): n for n in book.known}
    listed = {n: v for n, v in ((hub_name.get(r["name"], r["name"]), _row(r)) for r in listing) if v}
    kr = {**{r["name"]: v for r in etfs if (v := _row(r))}, **listed}
    return {"asof": market_asof(last_trading_day if kr else "", now), "listed": len(listed), "kr": kr, "us": foreign}
