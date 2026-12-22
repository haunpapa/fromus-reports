# -*- coding: utf-8 -*-
"""render 단계 — knowledge_base.json(+ai_digest.json) → kb.<청크>.<hash>.json + 허브 셸 + version.json·feed.json.

파싱·네트워크가 없다. bs4·yfinance 를 import 하지 않는다(collect 단계는 hublib/collect.py).
"""
import glob
import hashlib
import json
import os
import re
import sys


HUB_BTN_CSS = ("\n.hub-btn{display:inline-block;margin-top:22px;padding:11px 24px;"
               "border:1px solid var(--gold-border);border-radius:100px;background:var(--gold-bg);"
               "color:var(--gold);text-decoration:none;font-size:14px;font-weight:600;"
               "transition:all .2s ease}\n"
               ".hub-btn:hover{background:var(--gold);color:#fff;transform:translateY(-1px);"
               "box-shadow:0 4px 14px rgba(184,134,11,.2)}\n")

HUB_BTN_HTML = '\n  <a href="hub.html" class="hub-btn">📊 지식 허브 — 오늘 할 일·내 종목·찾기·일정·복습 →</a>'

APP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub")


def concat_app_js(app_dir=APP_DIR):
    """hub/*.js 를 파일명 사전순으로 이어붙인다 — 파일명 숫자가 곧 실행 순서."""
    files = sorted(glob.glob(os.path.join(app_dir, "*.js")))
    if not files:
        raise FileNotFoundError(f"앱 모듈 없음: {app_dir}/*.js")
    parts = []
    for p in files:
        with open(p, encoding="utf-8") as f:
            parts.append(f"/* ==== {os.path.basename(p)} ==== */\n" + f.read())
    return "\n".join(parts)


def emit_app_js(out_dir, app_js):
    """앱 JS 를 내용 해시 파일로 배출하고 파일명을 돌려준다. 구 해시는 render() 서두의 kb.* 정리와 같은 방식으로 정리."""
    h = hashlib.sha1(app_js.encode("utf-8")).hexdigest()[:10]
    name = f"hub.app.{h}.js"
    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
        f.write(app_js)
    return name


def inject_app_src(shell, app_name):
    """부트 스크립트의 /*APPSRC*/ 마커를 앱 JS 해시 경로로 치환. 치환 함수를 써서 백슬래시·$1 이 re 에 해석되지 않게 한다."""
    if "/*APPSRC*/" not in shell or "/*ENDAPPSRC*/" not in shell:
        raise ValueError("템플릿에 /*APPSRC*/ … /*ENDAPPSRC*/ 마커가 없습니다.")
    return re.sub(r"/\*APPSRC\*/.*?/\*ENDAPPSRC\*/",
                  lambda _m: f'/*APPSRC*/"./{app_name}"/*ENDAPPSRC*/', shell, count=1, flags=re.S)


def inject_app_preload(shell, app_name):
    """<head> 의 APPPRELOAD 마커를 앱 JS preload 링크로 치환. 마커 없으면(구 템플릿) 그대로."""
    link = f'<link rel="preload" as="script" href="./{app_name}">'
    return shell.replace("<!--APPPRELOAD-->", link)


def inject_kb_preload(shell, chunk_name):
    """<head> 의 KBPRELOAD 마커를 첫 화면 청크 preload 링크로 치환. 마커 없으면 그대로."""
    link = f'<link rel="preload" as="fetch" type="application/json" href="./{chunk_name}" crossorigin>'
    return shell.replace("<!--KBPRELOAD-->", link)


def inject_hub_button(index_path):
    if not os.path.exists(index_path):
        print(f"ℹ️ index.html 없음({index_path}) — 허브 버튼 주입 생략")
        return
    with open(index_path, encoding="utf-8") as f:
        html = f.read()
    if "hub-btn" in html:
        return  # 이미 주입됨
    changed = False
    if "</style>" in html:
        html = html.replace("</style>", HUB_BTN_CSS + "</style>", 1); changed = True
    m = re.search(r'(<p class="header-sub">.*?</p>)', html, re.S)
    if m:
        html = html[:m.end()] + HUB_BTN_HTML + html[m.end():]; changed = True
    if changed:
        with open(index_path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"→ {index_path} 에 지식 허브 버튼 주입 완료")


def _emit_json(out_dir, name, obj):
    """kb.<name>.<hash>.json 기록 → (파일명, 바이트 수). 해시는 청크 자신의 내용 — 안 바뀐 청크는 파일명이 유지된다."""
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    h = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:10]
    fname = f"kb.{name}.{h}.json"
    with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
        f.write(payload)
    return fname, len(payload.encode("utf-8"))


def _write_size_report(sizes, path="build/report.md"):
    """섹션별 바이트를 Markdown 표로 — CI Job Summary 에 붙인다 (Q1)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = "\n".join(f"| {k} | {v/1e6:.2f} MB |" for k, v in sizes.items())
    total = sum(sizes.values())
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"### kb 출력 크기\n\n| 파일 | raw |\n|---|---|\n{rows}\n| **합계** | **{total/1e6:.2f} MB** |\n")


def _load_ai(path="ai_digest.json"):
    """ai_digest.json (없거나 깨졌으면 None) — AI 요약은 있으면 덧붙이는 정보다."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"[WARN] {path} 를 읽지 못해 AI 요약 없이 진행합니다 — {e}", file=sys.stderr)
        return None


def _write_json(path, obj, **kw):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)


def _emit_chunks(out_dir, data):
    """청크를 모두 쓰고 (매니페스트, 크기) 를 돌려준다. 빈 청크는 매니페스트에서 빠진다."""
    from hublib.split import split_payload
    for old in glob.glob(os.path.join(out_dir, "kb.*.json")):
        os.remove(old)
    manifest, sizes = {}, {}
    for name, obj in split_payload(data).items():
        if obj:
            manifest[name], sizes[name] = _emit_json(out_dir, name, obj)
    return manifest, sizes


def build_shell(template, manifest, app_name):
    """셸 템플릿의 마커를 채운다. 첫 화면이 읽는 today 청크와 앱 JS 만 preload 한다."""
    if "/*KBURL*/" not in template or "/*ENDKBURL*/" not in template:
        raise ValueError("템플릿에 /*KBURL*/ … /*ENDKBURL*/ 마커가 없습니다.")
    shell = inject_app_preload(inject_kb_preload(inject_app_src(template, app_name), manifest["today"]), app_name)
    return re.sub(r"/\*KBURL\*/.*?/\*ENDKBURL\*/",
                  lambda _m: "/*KBURL*/" + json.dumps(manifest, ensure_ascii=False) + "/*ENDKBURL*/", shell, count=1, flags=re.S)


def render(json_in="knowledge_base.json", out="hub.html", template=None, index_path=None):
    from hublib.feed import build_feed
    from hublib.split import attach_ai
    with open(json_in, encoding="utf-8") as f:
        data = attach_ai(json.load(f), _load_ai())
    build = data.get("build") or {}
    out_dir = os.path.dirname(os.path.abspath(out))
    manifest, sizes = _emit_chunks(out_dir, data)
    # core 는 fromus-report 스킬(kb_context.py)이, today 는 셸의 새 데이터 알림이 읽는다
    _write_json(os.path.join(out_dir, "version.json"),
                {"core": manifest["core"], "today": manifest["today"], "generated": build.get("generated", "")})
    _write_json(os.path.join(out_dir, "feed.json"), build_feed(data, os.environ.get("SITE_BASE_URL", "")), indent=1)
    _write_size_report(sizes)

    tpl = template or os.path.join(os.path.dirname(APP_DIR), "hub_template.html")
    with open(tpl, encoding="utf-8") as f:
        source = f.read()
    for old in glob.glob(os.path.join(out_dir, "hub.app.*.js")):
        os.remove(old)
    shell = build_shell(source, manifest, emit_app_js(out_dir, concat_app_js()))
    with open(out, "w", encoding="utf-8") as f:
        f.write(shell)
    print(f"→ {out} ({os.path.getsize(out) // 1024} KB) + " + " · ".join(f"{n} {b / 1e6:.2f}MB" for n, b in sizes.items()))
    idx = index_path or os.path.join(os.path.dirname(out) or ".", "index.html")
    inject_hub_button(idx)
