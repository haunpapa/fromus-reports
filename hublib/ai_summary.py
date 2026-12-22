# -*- coding: utf-8 -*-
"""AI 요약 — 위클리 다이제스트(기존) + 데일리 3줄 + 종목 '왜 언급됐나' + 뉴스 neutral 플래그. 증분 캐시.

API 호출은 call(prompt, max_tokens) -> str 로 주입한다(테스트·오프라인). 계약: 스펙 §3.3 C6.
"""
import datetime
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

from hublib.ai_prompts import DAILY_PROMPT, NEWS_PROMPT, STOCK_PROMPT, WEEKLY_PROMPT
from hublib.config import _fmt_kst, talk_count, talk_mentions
from hublib.evidence import NameFinder, direct_mentions, excerpt

WINDOW_DAYS = 7
STOCK_JOBS_PER_RUN = 30
NEWS_BATCH = 40
NEWS_MAX_BATCHES = 5
AI_WORKERS = 6                # 종목·뉴스 호출 동시성 — API 레이트리밋 안쪽에서 지연만 겹치게
# max_tokens 상한 — Sonnet 5.6 은 thinking 토큰이 max_tokens 에 포함되고(effort 로만 조절, 끌 수 없음)
# 토크나이저가 4.6 대비 약 30% 더 쓴다. 잘리면 파싱 실패 → 실패 센티널이 7일 잠그므로 넉넉히 둔다.
WEEKLY_MAX_TOKENS = 2000      # 4.6 시절 1200 · 실측 출력 ≈870자
DAILY_MAX_TOKENS = 600        # 4.6 시절 400 · 3줄×40자
STOCK_MAX_TOKENS = 500        # 4.6 시절 200 · 60자 1문장
NEWS_MAX_TOKENS = 2500        # 4.6 시절 1500 · url 40개 재출력(≈3,200자 ASCII)
CACHE_VERSION = 1             # 파일 포맷 버전. 모델 전환은 버전 범프가 아니라 'model' 마커로 처리한다(_migrate_items)
_PENDING_KEY = "__news_batch__"
SUMMARY_PREFIXES = ("weekly:", "daily:", "stock:")   # 모델 산출물 — 모델이 바뀌면 버리고 재생성(실패 센티널 포함)


def _migrate_items(items, stored_model, model):
    """캐시 항목을 현재 모델에 맞춘다 — 모델이 같거나 미지정이면 그대로, 다르면 요약 키만 버린다.
    뉴스 플래그(news:*)와 pending 배치는 지킨다: 뉴스 재분류는 하루 200건 상한 때문에 전량(≈3천건)이면 3주가 걸리고,
    pending 배치는 이미 결제된 요청이다. 입력은 변경하지 않는다."""
    if not model or stored_model == model:
        return items
    return {k: v for k, v in items.items() if not k.startswith(SUMMARY_PREFIXES)}


class AiCache:
    """키 → 결과 캐시. 손상·버전 불일치 시 비어 있는 상태로 폴백.
    model 을 주면(CLI) 파일의 model 마커와 비교해 모델 전환 시 요약 키를 비운다 — 테스트·오프라인 호출자는 생략."""

    def __init__(self, path="build/ai_cache.json", model=None):
        self.path, self.model, self.data, self.dirty = path, model or "", {}, False
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("v") == CACHE_VERSION:
                stored = raw.get("model") or ""
                self.data = _migrate_items(raw.get("items") or {}, stored, self.model)
                self.dirty = bool(self.model) and stored != self.model   # 마커 갱신을 저장해야 다음 빌드가 또 지우지 않는다
        except Exception:
            self.data = {}

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value):
        self.data[key] = value
        self.dirty = True

    def save(self):
        if not self.dirty:
            return
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"v": CACHE_VERSION, "model": self.model, "items": self.data}, f, ensure_ascii=False)


def parse_json(text):
    """모델 응답에서 첫 JSON 객체를 뽑는다. 못 찾거나 깨졌으면 None."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _cutoff(kb):
    to = (kb.get("build") or {}).get("to") or ""
    return to, (datetime.date.fromisoformat(to) - datetime.timedelta(days=WINDOW_DAYS)).isoformat() if to else ""


def _recent(obj, cutoff):
    return [m for m in (obj.get("mentions") or []) if (m.get("date") or "") >= cutoff and "W" not in (m.get("date") or "")]


def weekly_ctx(kb):
    """최근 7일 스탠스·센티멘트·핫섹터·핫종목·이벤트 — 위클리 프롬프트 입력."""
    to, cutoff = _cutoff(kb)
    stance = [s for s in kb.get("stance", []) if (s.get("date") or "") >= cutoff and "W" not in (s.get("date") or "")]
    sec_top = sorted(((s["theme"], len(_recent(s, cutoff))) for s in kb.get("sectors", [])), key=lambda x: -x[1])[:8]
    stk_top = sorted(((s["name"], len(_recent({"mentions": talk_mentions(s)}, cutoff))) for s in kb.get("stocks", [])), key=lambda x: -x[1])[:15]
    return {"기간": f"{cutoff} ~ {to}",
            "데일리_스탠스": [{"date": s["date"], "headline": s.get("headline", ""), "quote": (s.get("quote") or "")[:300],
                            "points": (s.get("points") or [])[:4]} for s in stance][-7:],
            "센티멘트": [{"date": s["date"], "score": s["score"]} for s in kb.get("sentiment", []) if (s.get("date") or "") >= cutoff],
            "핫_섹터(언급수)": [f"{n} {c}회" for n, c in sec_top if c],
            "핫_종목(언급수)": [f"{n} {c}회" for n, c in stk_top if c],
            "포착된_이벤트": [{"seen": e["seen"], "title": e["title"]} for e in kb.get("events", []) if (e.get("seen") or "") >= cutoff][:12]}


def _day(m):
    """멘션의 실제 날짜 — 위클리 라벨('2026-W27')은 문자열로 비교하면 항상 최신이 된다."""
    return m.get("sort_date") or m.get("date") or ""


def stock_evidence(kb):
    """언급 많은 순으로 [{name, key, as_of, ctx}] — 그 종목 이름이 실제로 나온 기록이 있는 종목만.
    as_of 는 그런 기록의 최근 날짜다. 이유를 만들 때와 캐시에서 다시 읽을 때 모두 이 목록을 써야 키가 맞는다."""
    stocks = kb.get("stocks") or []
    finder = NameFinder([s["name"] for s in stocks])
    out = []
    for s in sorted(stocks, key=lambda x: (-talk_count(x), x.get("name") or "")):
        ms = sorted(direct_mentions(s, finder), key=_day, reverse=True)
        if not ms:
            continue
        ctx = [{"date": m.get("date"), "label": m.get("label") or m.get("theme") or "", "note": excerpt(s["name"], m.get("note") or "", finder)}
               for m in ms[:6]]
        out.append({"name": s["name"], "key": f"stock:{s['name']}:{_day(ms[0])}", "as_of": _day(ms[0]), "ctx": ctx})
    return out


def stock_jobs(kb, cache, limit=STOCK_JOBS_PER_RUN, evidence=None):
    """직접 근거가 있는 종목 가운데 (종목, 최근 언급일) 키가 캐시에 없는 것만 limit 개. evidence 는 이미 구한 목록(재계산 방지)."""
    return [e for e in (stock_evidence(kb) if evidence is None else evidence) if not _usable(cache.get(e["key"]))][:limit]


def news_batches(kb, cache, batch=NEWS_BATCH, max_batches=NEWS_MAX_BATCHES):
    """아직 분류 안 된 채팅 뉴스만 배치로. 하루 호출 상한 = batch × max_batches."""
    todo = [{"title": n.get("title") or "", "url": n.get("url") or ""}
            for n in ((kb.get("chat") or {}).get("news") or []) if n.get("url") and not cache.get(f"news:{n['url']}")]
    return [todo[i:i + batch] for i in range(0, min(len(todo), batch * max_batches), batch)]


def _j(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1)


_FAIL_KEY = "__fail__"
FAIL_MAX = 3           # 못 쓰는 답을 이 횟수 연속 받으면 TTL 동안 재시도하지 않는다 (호출 오류는 세지 않는다)
FAIL_TTL_DAYS = 7      # TTL 이 지나면 1회 더 시도 (모델·프롬프트가 고쳐졌을 수 있다)
LOG_ERROR_CHARS = 240  # 오류 사유(크레딧 부족 등)가 잘리지 않을 길이


def _fail_info(hit):
    """캐시 값이 실패 센티널이면 그 dict, 아니면 None."""
    return hit[_FAIL_KEY] if isinstance(hit, dict) and _FAIL_KEY in hit else None


def _usable(hit):
    """진짜 결과인가 — 실패 센티널·None 은 결과가 아니다."""
    return hit is not None and _fail_info(hit) is None


def _cached_or_call(cache, key, prompt, call, max_tokens, parse):
    """캐시 히트면 그대로. 못 쓰는 답(파싱 실패·거절·잘림)은 센티널로 캐시해 FAIL_MAX 회 이후 TTL 까지 재호출하지 않는다.

    call 이 낸 예외(크레딧·키·한도·통신)는 답을 받지 못한 것이라 세지 않는다 — 세면 원인을 고친 뒤에도
    7일간 요약이 비어 있게 된다(2026-12-22 크레딧 부족 때 실제로 그랬다). 응답을 받다 끊긴 호출은 과금될 수 있지만
    빌드당 호출 수가 정해져 있어(STOCK_JOBS_PER_RUN + 2) 비용이 불어나지 않는다.

    _run_stock_reasons 가 워커 스레드에서 부른다 — 센티널 cache.put 도 성공 put 과 같은
    단일 dict 연산(CPython)이라 스레드 안전성은 기존과 동일하다.
    """
    hit = cache.get(key)
    fail = _fail_info(hit)
    if fail:
        try:
            expiry = (datetime.date.fromisoformat(fail["at"]) + datetime.timedelta(days=FAIL_TTL_DAYS)).isoformat()
            if fail.get("n", 0) >= FAIL_MAX and datetime.date.today().isoformat() < expiry:
                return None
        except (KeyError, ValueError):
            fail = None            # 손상된 센티널 — 무시하고 재시도(다음 기록이 정상 형식으로 덮는다)
        hit = None
    if hit is not None:
        return hit
    try:
        text = call(prompt, max_tokens)
    except Exception as e:
        print(f"  ✗ AI {key}: 호출 실패(다음 빌드에서 재시도) — {repr(e)[:LOG_ERROR_CHARS]}")
        return None
    try:
        val = parse(parse_json(text))
    except Exception as e:
        print(f"  ✗ AI {key}: 응답 해석 실패 — {repr(e)[:LOG_ERROR_CHARS]}")
        val = None
    if val is not None:
        cache.put(key, val)                                     # 성공이 센티널을 덮는다
    else:
        n = (fail or {}).get("n", 0) + 1
        cache.put(key, {_FAIL_KEY: {"n": n, "at": datetime.date.today().isoformat()}})
    return val


def _run_weekly(kb, cache, call, to, cutoff):
    return _cached_or_call(cache, f"weekly:{cutoff}~{to}", WEEKLY_PROMPT.format(ctx=_j(weekly_ctx(kb))), call, WEEKLY_MAX_TOKENS,
                           lambda d: d if isinstance(d, dict) and d.get("title") else None)


def _run_daily(kb, cache, call, to):
    today = [s for s in kb.get("stance", []) if s.get("date") == to]
    if not today:
        return None
    ctx = {"스탠스": today[0], "센티멘트": [s for s in kb.get("sentiment", []) if s.get("date") == to]}
    d = _cached_or_call(cache, f"daily:{to}", DAILY_PROMPT.format(date=to, ctx=_j(ctx)), call, DAILY_MAX_TOKENS,
                        lambda d: d if isinstance(d, dict) and isinstance(d.get("lines"), list) else None)
    return {"date": to, "lines": [str(x) for x in d["lines"][:3]]} if d else None


def _run_stock_reasons(kb, cache, call):
    def one(job):
        return _cached_or_call(cache, job["key"], STOCK_PROMPT.format(name=job["name"], ctx=_j(job["ctx"])), call, STOCK_MAX_TOKENS,
                               lambda d: {"text": d["text"], "as_of": job["as_of"]} if isinstance(d, dict) and d.get("text") else None)

    evidence = stock_evidence(kb)
    with ThreadPoolExecutor(max_workers=AI_WORKERS) as ex:
        list(ex.map(one, stock_jobs(kb, cache, evidence=evidence)))
    # 이번에 만든 것과 전에 만들어 둔 것을 함께 싣는다 — 근거 목록에 없는 종목의 옛 문장은 캐시에 있어도 나가지 않는다
    return {e["name"]: cache.get(e["key"]) for e in evidence if _usable(cache.get(e["key"]))}


def _news_batch_requests(todo, model, chunk_size=NEWS_BATCH, effort=None):
    """미분류 뉴스 → (Batches API 요청 목록, {custom_id: [url]} 청크 멤버십). custom_id 'b<i>' 는 40건 묶음 인덱스.
    effort 가 있으면 동기 경로와 같은 output_config 를 싣는다(없으면 생략 — 구형 호출자 호환)."""
    chunks = [todo[i:i + chunk_size] for i in range(0, len(todo), chunk_size)]
    extra = {"output_config": {"effort": effort}} if effort else {}
    reqs = [{"custom_id": f"b{i}",
             "params": {"model": model, "max_tokens": NEWS_MAX_TOKENS, **extra,
                        "messages": [{"role": "user", "content": NEWS_PROMPT.format(ctx=_j(chunk))}]}}
            for i, chunk in enumerate(chunks)]
    return reqs, {f"b{i}": [it["url"] for it in chunk] for i, chunk in enumerate(chunks)}


def _apply_news_results(cache, results, chunk_urls):
    """배치 결과(각 항목 {'custom_id','text'}) → 항목별 news: 캐시 기록.

    동기 경로(_run_news_flags 의 기존 규칙)와 동일하게: 응답은 왔는데 그 청크의 특정 url 만 빠졌으면
    relevant 로 간주해 캐시한다 — 모델이 매일 같은 url 을 누락해 무한 재제출되는 것을 막는다.
    chunk_urls: {custom_id: [url, ...]} — 제출 시점에 pending 에 함께 저장해 둔 청크 멤버십.
    배치 내 개별 요청이 errored/expired 면 results 에 그 custom_id 가 없어 해당 청크 url 들이
    캐시되지 않고 다음날 자동 재제출된다 — 의도된 자기 치유(비용은 재시도 1회분).
    """
    for r in results:
        d = parse_json(r.get("text") or "")
        flags = d.get("flags") if isinstance(d, dict) and isinstance(d.get("flags"), dict) else {}
        urls = (chunk_urls or {}).get(r.get("custom_id") or "")
        if urls is None:
            urls = list(flags)      # 멤버십 유실(레거시 pending·캐시 롤백) 폴백 — 응답에 있는 url 만이라도 반영(자기 치유)
        for url in urls:
            flag = flags.get(url)
            if flag not in ("neutral", "relevant") and flags:
                flag = "relevant"
            if flag in ("neutral", "relevant"):
                cache.put(f"news:{url}", flag)


def _run_news_flags(kb, cache, call, batch=None):
    if batch is None:
        def one(chunk):                        # 배치는 캐시 키가 없다(항목별로 저장) — _cached_or_call 을 쓰지 않는다
            try:
                d = parse_json(call(NEWS_PROMPT.format(ctx=_j(chunk)), NEWS_MAX_TOKENS))
                return chunk, d.get("flags") if isinstance(d, dict) and isinstance(d.get("flags"), dict) else {}
            except Exception as e:
                print(f"  ✗ AI news batch: {repr(e)[:LOG_ERROR_CHARS]}")
                return chunk, {}

        with ThreadPoolExecutor(max_workers=AI_WORKERS) as ex:
            results = list(ex.map(one, news_batches(kb, cache)))
        for chunk, got in results:             # 캐시 기록은 메인 스레드에서만
            for item in chunk:
                flag = got.get(item["url"])
                if flag not in ("neutral", "relevant") and got:
                    flag = "relevant"      # 응답은 왔는데 이 url 만 빠짐 → 관련으로 보고 캐시 (매일 다시 묻지 않는다)
                if flag in ("neutral", "relevant"):
                    cache.put(f"news:{item['url']}", flag)
        return {n["url"]: "neutral" for n in ((kb.get("chat") or {}).get("news") or [])
                if n.get("url") and cache.get(f"news:{n['url']}") == "neutral"}

    # ── 배치 경로: ① 전일 배치 수거 ② 미분류분 새 배치 제출 ③ 캐시 기준 neutral 반환
    pending = cache.get(_PENDING_KEY)
    if isinstance(pending, dict) and pending.get("id"):
        try:
            if batch["retrieve"](pending["id"]) == "ended":
                _apply_news_results(cache, batch["results"](pending["id"]), pending.get("chunks"))
                cache.put(_PENDING_KEY, {})               # 수거 완료
        except Exception as e:
            print(f"  ✗ 뉴스 배치 수거 실패: {repr(e)[:LOG_ERROR_CHARS]}")
        left = cache.get(_PENDING_KEY)                    # 수거 성공이면 위에서 {} 로 비워져 이 블록은 건너뛴다
        if isinstance(left, dict) and left.get("id") and left.get("at"):
            try:
                age = (datetime.date.today() - datetime.date.fromisoformat(left["at"])).days
                if age >= 2:   # Batches 는 24h 내 ended 보장 — 그 뒤로도 수거가 안 되면 잠김으로 보고 푼다
                    print(f"  ⚠ 뉴스 배치 {left['id']} 미수거 {age}일 — pending 초기화(재제출 허용)")
                    cache.put(_PENDING_KEY, {})
            except ValueError:
                pass           # at 파싱 실패 — 무시(다음 제출이 정상 형식으로 덮는다)
    todo = [{"title": n.get("title") or "", "url": n.get("url") or ""}
            for n in ((kb.get("chat") or {}).get("news") or [])
            if n.get("url") and not cache.get(f"news:{n['url']}")]
    still = cache.get(_PENDING_KEY)
    if todo and not (isinstance(still, dict) and still.get("id")):   # 한 번에 한 배치만
        try:
            reqs, chunks = _news_batch_requests(todo[:NEWS_BATCH * NEWS_MAX_BATCHES], batch.get("model", ""),
                                                effort=batch.get("effort"))
            bid = batch["submit"](reqs)
            cache.put(_PENDING_KEY, {"id": bid, "at": datetime.date.today().isoformat(), "chunks": chunks})
        except Exception as e:
            print(f"  ✗ 뉴스 배치 제출 실패: {repr(e)[:LOG_ERROR_CHARS]}")
    return {n["url"]: "neutral" for n in ((kb.get("chat") or {}).get("news") or [])
            if n.get("url") and cache.get(f"news:{n['url']}") == "neutral"}


def _stage(fn, *args):
    """단계 격리 — 실패는 None 으로 흡수하고 로그만 남긴다."""
    try:
        return fn(*args)
    except Exception as e:
        print(f"  ✗ AI 단계 {fn.__name__} 실패: {repr(e)[:LOG_ERROR_CHARS]}")
        return None


def run(kb, cache, call, model="", batch=None):
    """kb + 캐시 + call → ai_digest.json 내용. 어떤 단계가 실패해도 나머지는 진행한다.

    batch(Batches API ops)가 주입되면 뉴스 플래그만 2단계 배치 경로로 — 나머지 단계는 동기 call.
    """
    to, cutoff = _cutoff(kb)
    return {"generated": _fmt_kst(), "range": f"{cutoff}~{to}", "model": model,
            "digest": _stage(_run_weekly, kb, cache, call, to, cutoff),
            "daily": _stage(_run_daily, kb, cache, call, to),
            "stock_reasons": _stage(_run_stock_reasons, kb, cache, call) or {},
            "news_flags": _stage(_run_news_flags, kb, cache, call, batch) or {}}
