# -*- coding: utf-8 -*-
"""셸 앱 JS 모듈 concat 주입 + kb 분할 순수 함수 테스트."""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_concat_app_js_is_in_filename_order_and_complete():
    from hublib.render import concat_app_js
    files = sorted(glob.glob(os.path.join(ROOT, "hub", "*.js")))
    assert len(files) >= 10, "hub/*.js 모듈이 없음 — Task 2 분리 스크립트를 먼저 실행"
    js = concat_app_js()
    pos = -1
    for p in files:
        body = open(p, encoding="utf-8").read()
        i = js.find(body)
        assert i > pos, f"{os.path.basename(p)} 가 빠졌거나 순서가 틀림"
        pos = i


def test_app_modules_do_not_reuse_a_global_name():
    """모듈은 한 파일로 이어 붙는다. function 이름이 겹치면 오류 없이 뒤엣것이 앞엣것을 덮어 다른 화면이 깨진다."""
    seen, dup = {}, []
    for p in sorted(glob.glob(os.path.join(ROOT, "hub", "*.js"))):
        for name in re.findall(r"^(?:async )?(?:function|const|let|var|class) +([A-Za-z_$][\w$]*)", open(p, encoding="utf-8").read(), re.M):
            if name in seen:
                dup.append(f"{name}: {seen[name]}, {os.path.basename(p)}")
            seen[name] = os.path.basename(p)
    assert len(seen) > 100 and dup == []


def test_inject_app_src_replaces_marker_without_backslash_mangling():
    from hublib.render import inject_app_src
    shell = 'const appSrc = /*APPSRC*/""/*ENDAPPSRC*/;'
    name = r"hub.app.\1$1abc.js"        # 백슬래시·$1 이 re.sub 치환에서 깨지면 안 된다 (치환 함수 패턴 확인)
    out = inject_app_src(shell, name)
    assert f'"./{name}"' in out
    assert "/*APPSRC*/" in out and "/*ENDAPPSRC*/" in out


def test_inject_kb_preload_replaces_marker():
    from hublib.render import inject_kb_preload
    shell = "<head>\n<!--KBPRELOAD-->\n</head>"
    out = inject_kb_preload(shell, "kb.today.abc123.json")
    assert '<link rel="preload" as="fetch" type="application/json" href="./kb.today.abc123.json" crossorigin>' in out
    assert "<!--KBPRELOAD-->" not in out


def test_inject_kb_preload_is_noop_without_marker():
    from hublib.render import inject_kb_preload
    assert inject_kb_preload("<head></head>", "kb.core.x.json") == "<head></head>"


def test_template_has_app_marker_and_no_inline_app_code():
    tpl = open(os.path.join(ROOT, "hub_template.html"), encoding="utf-8").read()
    assert "/*APPSRC*/" in tpl and "/*ENDAPPSRC*/" in tpl
    assert "function renderHome(" not in tpl, "앱 코드가 아직 템플릿에 인라인돼 있음"


def _mini_data():
    detail = {"rows": [], "sectors": [], "news": [{"d": "2026-08-22", "t": "실적", "o": "한경", "u": "https://x/1"},
                                                    {"d": "2026-08-21", "t": "맛집", "o": "한경", "u": "https://x/2"}]}
    return {
        "build": {"schema": 3, "generated": "2026-08-23 07:30", "to": "2026-08-22"},
        "reports": [{"type": "daily", "date": "2026-08-22", "id": "2026-08-22", "sort_date": "2026-08-22",
                     "file": "reports/daily/x.html", "headline": "H", "subhead": "S",
                     "timeline": [{"title": "t"}], "insights": [{"name": "n"}], "glossary": []}],
        "glossary": [{"term": "PER", "body": "..."}],
        "stocks": [{"name": "삼성전자", "count": 3, "mentions": [], "chat": {"count": 10}}, {"name": "기아", "count": 1, "mentions": []}],
        "sectors": [], "chat": {"news": [1]},
        "board": {"today": {"build": {}}, "stocks": {"a": {"삼성전자": detail}, "b": {}}, "quotes": {"kr": {}}, "trend": {"sectors": [], "views": []}, "find": [{"d": "x"}],
                  "findold": [], "quiz": [], "coverage": []},
    }


def _frozen(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def test_slim_reports_keeps_only_list_fields():
    from hublib.split import slim_reports
    assert slim_reports(_mini_data()["reports"]) == [{"type": "daily", "date": "2026-08-22", "id": "2026-08-22", "sort_date": "2026-08-22",
                                                      "file": "reports/daily/x.html", "headline": "H", "subhead": "S"}]


def test_split_payload_chunks():
    from hublib.split import split_payload
    data = _mini_data()
    chunks = split_payload(data)
    assert chunks["today"] == data["board"]["today"] and chunks["stocka"] == data["board"]["stocks"]["a"]
    assert chunks["glossary"] == data["glossary"], "fromus-report 스킬이 용어 중복 확인에 쓴다"
    assert all(name.isalpha() and name.islower() for name in chunks), "sw.js KB_RE 가 알아보는 이름이어야 옛 파일이 정리된다"


def test_core_keeps_what_report_skill_reads():
    """fromus-report 스킬(kb_context.py)이 배포된 core 청크에서 읽는 필드 — 빠지면 리포트 제작이 조용히 망가진다."""
    from hublib.split import split_payload
    data = {**_mini_data(), "principles": [1], "events": [2], "sentiment": [3], "series": {"코스피": []}}
    core = split_payload(data)["core"]
    assert {"build", "stocks", "sectors", "principles", "events", "sentiment", "series", "reports"} <= set(core)
    assert not {"board", "chat", "glossary"} & set(core) and all("chat" not in s for s in core["stocks"])


def test_split_and_attach_do_not_mutate_input():
    from hublib.split import attach_ai, split_payload
    data = _mini_data()
    before = _frozen(data)
    split_payload(attach_ai(data, _digest()))
    assert _frozen(data) == before


def _digest(day="2026-08-22"):
    return {"range": f"2026-08-16~{day}", "daily": {"date": day, "lines": ["한 줄"]}, "digest": {"title": "주간", "summary": "요약"},
            "stock_reasons": {"삼성전자": {"text": "HBM", "as_of": day}}, "news_flags": {"https://x/2": "neutral", "https://x/1": "relevant"}}


def test_attach_ai_adds_summary_reason_and_drops_neutral_news():
    from hublib.split import attach_ai
    board = attach_ai(_mini_data(), _digest())["board"]
    assert board["today"]["ai"] == {"daily": ["한 줄"], "weekly": {"title": "주간", "summary": "요약"}}
    stock = board["stocks"]["a"]["삼성전자"]
    assert stock["why"]["text"] == "HBM" and [n["u"] for n in stock["news"]] == ["https://x/1"]


def test_stale_ai_summary_is_not_shown_as_today():
    from hublib.split import attach_ai
    assert attach_ai(_mini_data(), _digest("2026-08-10"))["board"]["today"]["ai"] == {}


def test_without_ai_nothing_changes():
    from hublib.split import attach_ai
    data = _mini_data()
    assert attach_ai(data, None) is data


def test_chat_price_targets_are_not_published():
    """채팅 목표가는 싣지 않기로 했다(2026-08-23). 리포트에 적힌 목표가는 그대로 둔다."""
    from hublib.split import build_core
    data = {**_mini_data(), "whats_new": {"new_stocks": [1], "new_targets": [{"stock": "구글", "value": "300"}]},
            "stocks": [{"name": "구글", "chat_only": True, "targets": [{"value": "300", "sharer": "아무개"}]}, {"name": "삼성전자", "targets": [{"value": "90000"}]}]}
    core = build_core(data)
    assert "targets" not in core["stocks"][0] and core["stocks"][1]["targets"] == [{"value": "90000"}]
    assert core["whats_new"] == {"new_stocks": [1]}
    assert build_core({**data, "whats_new": None})["whats_new"] is None
