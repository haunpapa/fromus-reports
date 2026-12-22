# -*- coding: utf-8 -*-
"""종목 화면의 주가 그래프 자료 — 첫 리포트 날부터의 일별 종가 {종목: {d: [날짜], v: [종가], c: 해외 통화 기호}}. 장이 끝난 날만 싣는다.

국내는 두 원본을 함께 쓴다. 네이버 일봉은 빠진 날이 없고 액면분할이 반영돼 있지만 야간 거래 가격이 섞여 공식 종가와 1%쯤 다르다.
거래소 날짜별 파일은 공식 종가지만 빠지거나 비었거나 장중에 만들어진 날이 있다. 그래서 일봉을 뼈대로 두고, 파일에 맞는 값이 있으면 그 값을 쓴다.
"""
import datetime
import gzip
import json
import os
import queue
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from hublib import krx
from hublib.quotes import currency, foreign_tickers, is_closed, listed_codes

CACHE_PATH = "build/krx_closes.json.gz"
CACHE_VERSION = 1
WORKERS = 8
GIVE_UP = 16                 # 실패가 이만큼 쌓이면 원본이 멈춘 것으로 보고 나머지를 묻지 않는다 (제한 시간을 종목마다 기다리면 빌드가 끊긴다)
TIME_LIMIT = 150             # 초. 느리지만 응답은 하는 원본 — 이만큼 지나면 받은 것까지만 싣는다
TOLERANCE = 0.03             # 일봉과 이보다 더 다르면 분할 전 값이거나 잘못 만들어진 파일이다
STEADY_DAYS, STEADY = 5, TOLERANCE # 앞뒤 닷새의 가운데 값이 일봉과 이만큼 안쪽이면 분할·권리락이 없는 구간이다
SWING, SWING_ALONE = 0.45, 0.1    # 그 구간에서 야간 거래로 벌어졌다고 볼 폭 — 두 파일이 같은 값을 말할 때 / 파일이 하나뿐일 때
_clock = time.monotonic
REFETCH_DAYS = 3             # 최근 파일은 마감 뒤 값으로 바뀔 수 있어 다시 받는다


def _each(items, load, what):
    """{이름: load(값)}. 하나가 실패해도 나머지는 그대로 싣고, 원본이 멈췄으면 일찍 그만둔다."""
    failed, until = queue.SimpleQueue(), _clock() + TIME_LIMIT
    stopped = lambda: failed.qsize() >= GIVE_UP or _clock() > until

    def one(item):
        if stopped():
            return item[0], None
        try:
            return item[0], load(item[1])
        except Exception as e:
            failed.put(item[0])
            if failed.qsize() <= 3:
                print(f"[WARN] {item[0]} {what} 자료를 받지 못했습니다 — {repr(e)[:100]}")
            return item[0], None

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        got = {name: value for name, value in pool.map(one, items.items()) if value is not None}
    if len(got) < len(items):
        print(f"[WARN] {what} — {len(items)}개 가운데 {len(got)}개만 받았습니다{' (원본이 멈췄거나 느려 그만둠)' if stopped() else ''}")
    return got


# ── 거래소 날짜별 파일 ──

def _read_cache(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            saved = json.load(f)
        return saved["days"] if saved.get("v") == CACHE_VERSION else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, EOFError) as e:
        print(f"[WARN] 거래소 종가 캐시를 읽지 못해 새로 받습니다 — {repr(e)[:100]}")
        return {}


def _write_cache(path, days):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump({"v": CACHE_VERSION, "days": days}, f, separators=(",", ":"))


def _closes(text):
    """파일 → {코드: [종가, 전일 종가]}. 전일 종가는 앞 날짜 파일이 잘못됐을 때 그날의 값이 된다."""
    return {r["code"]: [round(r["close"]), round(r["close"] - r["changes"])] for r in krx.parse(text)["rows"] if r["close"]}


def exchange_files(days, today, path=CACHE_PATH, download=krx.download):
    """{날짜: {코드: [종가, 전일 종가]}}. 받지 못한 날은 전에 저장한 것을 쓰고, 그것도 없으면 뺀다."""
    saved = {d: v for d, v in _read_cache(path).items() if d in set(days)}
    fresh_from = (today - datetime.timedelta(days=REFETCH_DAYS)).isoformat()

    def load(day):
        text = download(day)
        return _closes(text) if text else {}

    got = _each({d: d for d in days if d not in saved or d >= fresh_from}, load, "거래소 종가")
    if got:
        _write_cache(path, {**saved, **got})
    return {**saved, **got}


# ── 종가 고르기 ──

def _near(value, price, limit=TOLERANCE):
    return bool(value) and abs(value / price - 1) <= limit


def _settle(points, own, following):
    """일봉 [(날짜, 가격)] 을 공식 종가로 바꾼다. own: 그날 파일의 종가, following: 다음 날 파일의 전일 종가(없으면 None).

    120종목 19,600일을 야후의 공식 종가와 견주어 고른 규칙이다. 다음 날 파일의 전일 종가가 가장 정확하고(그날 파일은 마감 전에 만들어진 날이 있다),
    분할·권리락 전의 파일 값은 여러 날 내리 일봉과 어긋나므로 그 구간에서는 일봉에 가까운 값만 쓴다.
    """
    ratio = [(f or o or p) / p for (_, p), o, f in zip(points, own, following)]
    span = 2 * STEADY_DAYS + 1                                                         # 상장 첫 주와 마지막 주도 같은 날 수로 본다
    around = lambda i: ratio[max(0, min(i - STEADY_DAYS, len(ratio) - span)):][:span]
    steady = [abs(statistics.median(around(i)) - 1) <= STEADY for i in range(len(ratio))]

    def close(i, price):
        o, f = own[i], following[i]
        if steady[i] and o and f and _near(o, f) and _near(f, price, SWING):
            return f
        if steady[i] and o and not f and _near(o, price, SWING_ALONE):
            return o
        return next((v for v in (f, o) if _near(v, price)), price)

    return [(d, close(i, p)) for i, (d, p) in enumerate(points)]


def _series(points):
    return {"d": [d for d, _ in points], "v": [v for _, v in points]}


def korean_closes(codes, since, now, asof, bars_of=krx.daily_prices, files_of=None):
    """codes {이름: 종목코드}, asof: 시세표의 기준일 {date, intraday}. 장중에 만든 파일의 값은 종가로 쓰지 않는다."""
    bars = _each(codes, lambda code: [(d, v) for d, v in bars_of(code) if d >= since and krx.has_ended(d, now)], "일봉")
    days = sorted({d for points in bars.values() for d, _ in points})
    files = (files_of or (lambda ds: exchange_files(ds, now.date())))(days) if days else {}
    settled = asof["intraday"] is False
    after = dict(zip(days, days[1:]))
    cell = lambda day, code, k: ((files.get(day) or {}).get(code) or (None, None))[k]

    def official(code, points):
        own = [cell(d, code, 0) if settled or d != asof["date"] else None for d, _ in points]
        closes = _settle(points, own, [cell(after.get(d), code, 1) for d, _ in points])
        last, price = closes[-1]
        return [*closes[:-1], (last, own[-1] or price if settled and last == asof["date"] else price)]       # 끝은 시세표와 같은 파일의 값

    return {n: _series(official(codes[n], points)) for n, points in bars.items() if len(points) > 1}


def _yahoo_bars(ticker, since):
    import yfinance as yf
    closes = yf.Ticker(ticker).history(start=since, interval="1d", auto_adjust=False)["Close"]
    return [(i.date().isoformat(), float(v)) for i, v in closes.items() if v == v]


def _with_quote(points, quote):
    """야후는 자정이 지나면 마지막 일봉을 비운다. 시세표가 더 새로운 종가를 알면 그 날을 잇는다 — 같은 화면의 두 값이 어긋나지 않게."""
    if not quote or quote[4] or (points and quote[2] <= points[-1][0]):
        return points
    return [*points, (quote[2], quote[0])]


def foreign_closes(tickers, since, now, quotes, bars_of=_yahoo_bars):
    """tickers {이름: 야후 티커}, quotes: 해외 시세표. 선물은 월물이 바뀌는 날 값이 끊겨 싣지 않는다."""
    wanted = {n: t for n, t in tickers.items() if not t.endswith("=F")}
    bars = _each(wanted, lambda t: [(d, round(v, 2)) for d, v in bars_of(t, since) if is_closed(t, d, now)], "해외 일봉")
    return {n: {**_series(_with_quote(points, quotes.get(n))), "c": currency(wanted[n])} for n, points in bars.items() if len(points) > 1}


def fetch_charts(names, snap, quotes, chat, book, since, now):
    """기록이 있는 종목(names)의 그래프 자료. quotes: 화면의 시세표. 시세를 받지 않는 빌드(QUOTES_SKIP)에서는 빈 표."""
    if os.environ.get("QUOTES_SKIP") == "1" or not since:
        return {}
    wanted = set(names)
    abroad = {n: t for n, t in foreign_tickers(chat).items() if n in wanted}
    home = {n: c for n, c in listed_codes(snap["rows"], book).items() if n in wanted and n not in abroad}
    return {**korean_closes(home, since, now, quotes["asof"]), **foreign_closes(abroad, since, now, quotes["us"])}
