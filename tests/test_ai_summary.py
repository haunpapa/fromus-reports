# -*- coding: utf-8 -*-
"""AI 증분 요약 — 캐시·잡 선택·오케스트레이션. API 는 가짜 call 로 대체."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _kb():
    return {
        "build": {"to": "2026-08-22", "generated": "2026-08-22 07:30"},
        "stance": [{"date": "2026-08-22", "headline": "H", "quote": "Q", "points": ["p1"]}],
        "sentiment": [{"date": "2026-08-22", "score": 10}],
        "events": [], "sectors": [{"theme": "반도체·메모리", "mentions": [{"date": "2026-08-22"}]}],
        "stocks": [{"name": "삼성전자", "count": 9, "mentions": [{"date": "2026-08-22", "label": "기관 순매수", "note": "삼성전자 n1"}]},
                   {"name": "기아", "count": 2, "mentions": [{"date": "2026-07-01", "label": "자동차", "note": "기아 n2"}]}],
        "chat": {"news": [{"title": "반도체 급등", "url": "https://x/1"}, {"title": "맛집 추천", "url": "https://x/2"}]},
    }


def test_cache_roundtrip(tmp_path):
    from hublib.ai_summary import AiCache
    c = AiCache(str(tmp_path / "ai.json")); assert c.get("k") is None
    c.put("k", {"a": 1}); c.save()
    assert AiCache(str(tmp_path / "ai.json")).get("k") == {"a": 1}


def test_parse_json_extracts_object_from_text():
    from hublib.ai_summary import parse_json
    assert parse_json('앞말 {"a": [1, 2]} 뒷말') == {"a": [1, 2]}
    assert parse_json("no json") is None


def test_stock_jobs_skip_cached_and_cap(tmp_path):
    from hublib.ai_summary import AiCache, stock_jobs
    c = AiCache(str(tmp_path / "ai.json"))
    jobs = stock_jobs(_kb(), c, limit=10)
    assert [j["name"] for j in jobs] == ["삼성전자", "기아"]
    assert jobs[0]["key"] == "stock:삼성전자:2026-08-22"
    c.put("stock:삼성전자:2026-08-22", {"text": "x", "as_of": "2026-08-22"})
    assert [j["name"] for j in stock_jobs(_kb(), c, limit=10)] == ["기아"]
    assert len(stock_jobs(_kb(), c, limit=1)) == 1


def test_stock_jobs_ignore_ticker_only_mentions():
    """오버뷰 티커에는 등락률만 있고 '왜 언급됐나'의 근거가 없다 — 하루 한도와 순위를 차지하지 않게 한다."""
    from hublib.ai_summary import AiCache, stock_jobs
    tick = {"date": "2026-12-22", "source": "티커", "label": "오버뷰 티커", "note": "엔비디아(21일) +0.16%"}
    card = {"date": "2026-12-18", "source": "테마", "label": "전력", "note": "LS일렉트릭·삼성전자 수주 소식"}
    kb = {"stocks": [{"name": "엔비디아", "count": 5, "ticker_count": 5, "mentions": [tick] * 5},
                     {"name": "삼성전자", "count": 4, "ticker_count": 3, "mentions": [card, tick, tick, tick]},
                     {"name": "LS일렉트릭", "count": 2, "ticker_count": 0, "mentions": [card, card]}]}
    jobs = stock_jobs(kb, AiCache(path="/nonexistent/skip-load.json"))
    assert [(j["name"], j["as_of"], len(j["ctx"])) for j in jobs] == [("LS일렉트릭", "2026-12-18", 2), ("삼성전자", "2026-12-18", 1)]


def _ticker_kb():
    card = {"date": "2026-12-21", "sort_date": "2026-12-21", "source": "테마", "label": "반도체", "note": "삼성전자 HBM 증설"}
    tick = {"date": "2026-12-22", "sort_date": "2026-12-22", "source": "티커", "label": "오버뷰 티커", "note": "−1.2%"}
    return {"build": {"to": "2026-12-22"}, "stocks": [{"name": "삼성전자", "count": 2, "ticker_count": 1, "mentions": [card, tick]},
                                                      {"name": "엔비디아", "count": 2, "ticker_count": 2, "mentions": [tick, tick]}]}


def test_stock_reason_survives_next_build_when_ticker_is_newer(tmp_path):
    """이유를 만들 때와 캐시에서 다시 읽을 때 같은 날짜를 써야 한다 — 다르면 다음 빌드에서 이유가 사라진다."""
    from hublib.ai_summary import AiCache, _run_stock_reasons
    cache = AiCache(str(tmp_path / "ai.json"))
    call = lambda *a, **k: '{"text": "HBM 증설로 언급"}'
    first = _run_stock_reasons(_ticker_kb(), cache, call)
    assert list(first) == ["삼성전자"] and _run_stock_reasons(_ticker_kb(), cache, call) == first


def _shared_card_kb():
    """SK스퀘어는 11월에만 자기 이야기가 있고 12월 카드에는 이름만 함께 묶였다. 셀트리온은 자기 이야기가 없다."""
    semi = {"date": "2026-12-22", "sort_date": "2026-12-22", "source": "테마", "label": "반도체", "note": "삼성전자와 SK하이닉스가 내렸어요."}
    own = {"date": "2026-11-23", "sort_date": "2026-11-23", "source": "테마", "label": "앤트로픽 지분", "note": "SK스퀘어는 강보합이었습니다."}
    bio = {"date": "2026-12-16", "sort_date": "2026-12-16", "source": "테마", "label": "제약 · 바이오", "note": "삼성바이오로직스는 약세였어요."}
    return {"build": {"to": "2026-12-22"}, "stocks": [{"name": "SK하이닉스", "count": 9, "mentions": [semi]},
                                                      {"name": "SK스퀘어", "count": 8, "mentions": [own, semi]},
                                                      {"name": "셀트리온", "count": 7, "mentions": [bio]}]}


def test_stock_jobs_use_only_mentions_that_name_the_stock():
    from hublib.ai_summary import AiCache, stock_jobs
    jobs = stock_jobs(_shared_card_kb(), AiCache(path="/nonexistent/x.json"))
    assert [(j["name"], j["key"], j["as_of"], len(j["ctx"])) for j in jobs] == [
        ("SK하이닉스", "stock:SK하이닉스:2026-12-22", "2026-12-22", 1), ("SK스퀘어", "stock:SK스퀘어:2026-11-23", "2026-11-23", 1)]


def test_stock_context_reaches_the_name_when_it_comes_late():
    from hublib.ai_summary import AiCache, stock_jobs
    note = "연료전지 도입 계획이 나왔어요. " * 10 + "코세스는 셀 장비를 맡았습니다."
    kb = {"stocks": [{"name": "코세스", "count": 1, "mentions": [{"date": "2026-12-01", "source": "테마", "label": "연료전지", "note": note}]}]}
    assert "코세스는 셀 장비" in stock_jobs(kb, AiCache(path="/nonexistent/x.json"))[0]["ctx"][0]["note"]


def test_stock_without_evidence_does_not_take_a_daily_slot():
    from hublib.ai_summary import AiCache, stock_jobs
    kb = _shared_card_kb()
    kb = {**kb, "stocks": list(reversed(kb["stocks"][1:])) + kb["stocks"][:1]}
    kb = {**kb, "stocks": [{**s, "count": 99} if s["name"] == "셀트리온" else s for s in kb["stocks"]]}
    assert [j["name"] for j in stock_jobs(kb, AiCache(path="/nonexistent/x.json"), limit=2)] == ["SK하이닉스", "SK스퀘어"]


def test_cached_reason_without_evidence_is_no_longer_shown():
    """이미 캐시에 있는 '직접 언급은 없어요' 문장도 다음 빌드부터 화면에 나가지 않는다."""
    from hublib.ai_summary import AiCache, _run_stock_reasons
    cache = AiCache(path="/nonexistent/x.json")
    cache.put("stock:셀트리온:2026-12-16", {"text": "셀트리온 직접 언급은 없고 업종 흐름만", "as_of": "2026-12-16"})
    cache.put("stock:SK스퀘어:2026-12-22", {"text": "SK스퀘어 직접 언급은 없어요", "as_of": "2026-12-22"})
    cache.put("stock:SK하이닉스:2026-12-22", {"text": "주가 등락", "as_of": "2026-12-22"})
    out = _run_stock_reasons(_shared_card_kb(), cache, lambda p, m: '{"text": "지분 이야기로 언급"}')
    assert out == {"SK하이닉스": {"text": "주가 등락", "as_of": "2026-12-22"}, "SK스퀘어": {"text": "지분 이야기로 언급", "as_of": "2026-11-23"}}


def test_weekly_hot_stocks_ignore_ticker_mentions():
    from hublib.ai_summary import weekly_ctx
    assert weekly_ctx(_ticker_kb())["핫_종목(언급수)"] == ["삼성전자 1회"]


def test_news_batches_skip_cached(tmp_path):
    from hublib.ai_summary import AiCache, news_batches
    c = AiCache(str(tmp_path / "ai.json"))
    c.put("news:https://x/1", "relevant")
    b = news_batches(_kb(), c, batch=40, max_batches=5)
    assert b == [[{"title": "맛집 추천", "url": "https://x/2"}]]


def test_run_orchestrates_with_fake_call_and_caches(tmp_path):
    from hublib.ai_summary import AiCache, run
    calls = []

    def fake(prompt, max_tokens):
        calls.append(prompt)
        if "주간 다이제스트" in prompt:
            return json.dumps({"title": "t", "summary": "s", "themes": [], "stocks": [], "risks": []})
        if "3줄" in prompt:
            return json.dumps({"lines": ["a", "b", "c"]})
        if "뉴스 제목" in prompt:
            return json.dumps({"flags": {"https://x/1": "relevant", "https://x/2": "neutral"}})
        return json.dumps({"text": "최근 기관 순매수로 언급"})
    c = AiCache(str(tmp_path / "ai.json"))
    out = run(_kb(), c, fake, model="m")
    assert out["digest"]["title"] == "t" and out["daily"] == {"date": "2026-08-22", "lines": ["a", "b", "c"]}
    assert out["stock_reasons"]["삼성전자"]["text"] == "최근 기관 순매수로 언급"
    assert out["news_flags"] == {"https://x/2": "neutral"}
    n1 = len(calls)
    out2 = run(_kb(), c, fake, model="m")        # 두 번째 실행은 전부 캐시 히트
    assert len(calls) == n1 and out2["news_flags"] == out["news_flags"]


def test_run_survives_bad_responses(tmp_path):
    from hublib.ai_summary import AiCache, run
    out = run(_kb(), AiCache(str(tmp_path / "ai.json")), lambda p, m: "garbage", model="m")
    assert out["digest"] is None and out["daily"] is None and out["stock_reasons"] == {} and out["news_flags"] == {}


def test_failed_call_writes_sentinel_and_stops_after_max():
    """실패도 캐시한다 — FAIL_MAX 회 이후엔 재호출하지 않는다 (비용 무한 반복 차단, 2026-09)."""
    from hublib.ai_summary import AiCache, _cached_or_call, FAIL_MAX
    cache = AiCache(path="/nonexistent/skip-load.json")
    calls = {"n": 0}

    def bad_call(prompt, max_tokens):
        calls["n"] += 1
        return "이건 JSON 이 아님"

    for _ in range(FAIL_MAX + 2):
        assert _cached_or_call(cache, "k", "p", bad_call, 100, lambda d: d) is None
    assert calls["n"] == FAIL_MAX          # 이후 호출은 센티널이 흡수


def test_call_error_never_locks_and_recovers_same_day():
    """크레딧·키·통신 오류는 답을 못 받은 것이라 횟수에 넣지 않는다 — 고친 뒤 다음 빌드에서 바로 만들어져야 한다.
    (2026-12-22: 크레딧 부족 3회로 위클리·데일리가 7일 잠겨, 충전해도 요약이 안 나왔다)"""
    from hublib.ai_summary import AiCache, _cached_or_call, FAIL_MAX
    cache = AiCache(path="/nonexistent/skip-load.json")

    def broke(prompt, max_tokens):
        raise RuntimeError("HTTP 400 invalid_request_error: Your credit balance is too low")

    for _ in range(FAIL_MAX + 2):
        assert _cached_or_call(cache, "k", "p", broke, 100, lambda d: d) is None
    assert cache.get("k") is None
    assert _cached_or_call(cache, "k", "p", lambda p, m: '{"text": "정상"}', 100, lambda d: d) == {"text": "정상"}


def test_call_error_leaves_bad_answer_count_untouched():
    from hublib.ai_summary import AiCache, _cached_or_call, _FAIL_KEY
    cache = AiCache(path="/nonexistent/skip-load.json")
    _cached_or_call(cache, "k", "p", lambda p, m: "깨진 응답", 100, lambda d: d)
    before = cache.get("k")
    assert before[_FAIL_KEY]["n"] == 1
    _cached_or_call(cache, "k", "p", lambda p, m: (_ for _ in ()).throw(TimeoutError()), 100, lambda d: d)
    assert cache.get("k") == before


def test_answer_that_breaks_parse_still_counts():
    """답은 왔는데 모양이 틀려 parse 가 예외를 내는 경우 — 돈을 낸 실패이므로 센다."""
    from hublib.ai_summary import AiCache, _cached_or_call, _FAIL_KEY
    cache = AiCache(path="/nonexistent/skip-load.json")
    assert _cached_or_call(cache, "k", "p", lambda p, m: '{"a": 1}', 100, lambda d: d["없는키"]) is None
    assert cache.get("k")[_FAIL_KEY]["n"] == 1


def test_call_error_log_shows_the_reason(capsys):
    from hublib.ai_summary import AiCache, _cached_or_call
    msg = "HTTP 400 invalid_request_error: Your credit balance is too low to access the Anthropic API."
    _cached_or_call(AiCache(path="/nonexistent/x.json"), "daily:2026-12-22", "p",
                    lambda p, m: (_ for _ in ()).throw(RuntimeError(msg)), 100, lambda d: d)
    assert msg in capsys.readouterr().out


def test_success_after_failure_overwrites_sentinel():
    from hublib.ai_summary import AiCache, _cached_or_call
    cache = AiCache(path="/nonexistent/skip-load.json")
    assert _cached_or_call(cache, "k", "p", lambda p, m: "깨진 응답", 100, lambda d: d) is None
    ok = _cached_or_call(cache, "k", "p", lambda p, m: '{"text": "정상"}', 100, lambda d: d)
    assert ok == {"text": "정상"}
    assert _cached_or_call(cache, "k", "p", lambda p, m: (_ for _ in ()).throw(RuntimeError()), 100, lambda d: d) == {"text": "정상"}


def test_corrupt_sentinel_is_ignored_and_retried():
    """손상된 센티널(at 누락 등)은 예외 없이 무시하고 재시도한다."""
    from hublib.ai_summary import AiCache, _cached_or_call, _FAIL_KEY
    cache = AiCache(path="/nonexistent/skip-load.json")
    cache.put("k", {_FAIL_KEY: {"n": 99}})          # at 없음 — 해석 불가
    calls = {"n": 0}

    def ok_call(prompt, max_tokens):
        calls["n"] += 1
        return '{"text": "정상"}'

    assert _cached_or_call(cache, "k", "p", ok_call, 100, lambda d: d) == {"text": "정상"}
    assert calls["n"] == 1                          # 예외 없이 재시도(호출 발생)


def test_run_isolates_stage_failures(monkeypatch):
    """한 단계가 터져도 나머지 단계는 진행한다 — docstring 의 계약을 실제로 지킨다."""
    import hublib.ai_summary as A
    cache = A.AiCache(path="/nonexistent/skip-load.json")
    monkeypatch.setattr(A, "_run_weekly", lambda *a: (_ for _ in ()).throw(RuntimeError("weekly boom")))
    kb = {"build": {"to": "2026-09-01"}, "stance": [], "sentiment": [], "stocks": [], "chat": {}}
    out = A.run(kb, cache, lambda p, m: '{"lines": ["a"]}')
    assert out["digest"] is None            # 터진 단계는 None
    assert "stock_reasons" in out and "news_flags" in out   # 나머지는 실행됨


def test_stock_jobs_retries_key_with_fail_sentinel():
    """실패 센티널은 '결과 있음'이 아니다 — stock_jobs 가 재시도 대상으로 취급해야 한다."""
    from hublib.ai_summary import AiCache, stock_jobs, _FAIL_KEY
    cache = AiCache(path="/nonexistent/skip-load.json")
    kb = {"stocks": [{"name": "삼성전자", "count": 3,
                      "mentions": [{"date": "2026-09-01", "label": "l", "note": "삼성전자 n"}]}]}
    cache.put("stock:삼성전자:2026-09-01", {_FAIL_KEY: {"n": 1, "at": "2026-09-01"}})
    assert [j["name"] for j in stock_jobs(kb, cache)] == ["삼성전자"]


def _news_kb(urls):
    return {"build": {"to": "2026-09-01"},
            "chat": {"news": [{"title": f"t{i}", "url": u} for i, u in enumerate(urls)]}}


def test_news_batch_submit_error_log_shows_the_reason(capsys):
    """CI 가 실제로 타는 배치 경로 — SDK 예외는 앞머리가 길어 80자에서 자르면 사유가 안 보였다."""
    from hublib.ai_summary import AiCache, _run_news_flags
    msg = ("Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', "
           "'message': 'Your credit balance is too low to access the Anthropic API.'}}")

    def submit(reqs):
        raise RuntimeError(msg)

    batch = {"submit": submit, "retrieve": lambda i: "", "results": lambda i: [], "model": "m", "effort": "medium"}
    _run_news_flags(_news_kb(["https://a"]), AiCache(path="/nonexistent/x.json"), None, batch=batch)
    assert "credit balance is too low" in capsys.readouterr().out


def test_news_batch_submits_and_records_pending():
    """배치 경로: 미분류 뉴스를 제출하고 배치 id 를 캐시에 남긴다. 동기 호출은 하지 않는다."""
    from hublib.ai_summary import AiCache, _run_news_flags, _PENDING_KEY
    cache = AiCache(path="/nonexistent/x.json")
    submitted = {}

    def submit(reqs):
        submitted["reqs"] = reqs
        return "batch_abc"

    batch = {"submit": submit, "retrieve": lambda i: "in_progress", "results": lambda i: []}
    out = _run_news_flags(_news_kb(["https://a", "https://b"]), cache, call=None, batch=batch)
    assert out == {}                                     # 아직 분류 결과 없음
    assert cache.get(_PENDING_KEY)["id"] == "batch_abc"
    assert submitted["reqs"], "미분류 뉴스가 배치 요청으로 제출돼야 함"


def test_news_batch_collects_finished_results():
    """전일 배치가 끝났으면 결과를 캐시에 반영하고 pending 을 지운 뒤 새 배치를 제출한다."""
    import json as _j
    from hublib.ai_summary import AiCache, _run_news_flags, _PENDING_KEY
    cache = AiCache(path="/nonexistent/x.json")
    cache.put(_PENDING_KEY, {"id": "batch_old", "at": "2026-08-31",
                             "chunks": {"b0": ["https://a", "https://b"]}})
    results = [{"custom_id": "b0", "text": _j.dumps({"flags": {"https://a": "neutral", "https://b": "relevant"}})}]
    batch = {"submit": lambda reqs: "batch_new", "retrieve": lambda i: "ended",
             "results": lambda i: results}
    out = _run_news_flags(_news_kb(["https://a", "https://b", "https://c"]), cache, call=None, batch=batch)
    assert out == {"https://a": "neutral"}
    assert cache.get("news:https://a") == "neutral" and cache.get("news:https://b") == "relevant"
    assert cache.get(_PENDING_KEY)["id"] == "batch_new"   # 남은 c 가 새 배치로


def test_news_batch_stale_pending_reset_allows_resubmit():
    """2일 이상 미수거 pending 은 잠김으로 보고 초기화 — 새 배치 제출을 허용한다."""
    import datetime as _dt
    from hublib.ai_summary import AiCache, _run_news_flags, _PENDING_KEY
    cache = AiCache(path="/nonexistent/x.json")
    stale_at = (_dt.date.today() - _dt.timedelta(days=2)).isoformat()
    cache.put(_PENDING_KEY, {"id": "batch_stuck", "at": stale_at, "chunks": {"b0": ["https://a"]}})
    batch = {"submit": lambda reqs: "batch_new", "retrieve": lambda i: "in_progress",
             "results": lambda i: []}
    out = _run_news_flags(_news_kb(["https://a"]), cache, call=None, batch=batch)
    assert out == {}
    assert cache.get(_PENDING_KEY)["id"] == "batch_new"   # stale 이 풀려 재제출됨


def test_news_flags_sync_fallback_without_batch():
    """batch 미주입(키 없음·SDK 없음) 시 기존 동기 경로 그대로."""
    import json as _j
    from hublib.ai_summary import AiCache, _run_news_flags
    cache = AiCache(path="/nonexistent/x.json")
    call = lambda p, m: _j.dumps({"flags": {"https://a": "neutral"}})
    out = _run_news_flags(_news_kb(["https://a"]), cache, call)
    assert out == {"https://a": "neutral"}
