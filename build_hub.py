#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""프롬어스 지식허브 빌더 — CLI. 로직은 hublib/ 패키지에 있다.

  --phase collect : 파싱·집계·시세 → knowledge_base.json (무거움)
  --phase render  : knowledge_base.json(+ai_digest.json) → kb.<청크>.<hash>.json + 허브 셸 (bs4·yfinance 불필요)
  --phase check   : 리포트에 있는데 허브가 못 읽는 데이터가 있는지 검사 → 끊겼으면 종료 코드 1
  --phase all     : collect → render (기본값)
"""
import argparse
import json
import os
import sys

HEALTH_REPORT = "build/health.md"


def _ai_date(path="ai_digest.json"):
    """AI 데일리 요약의 기준일. 파일이 없거나 깨졌으면 ''."""
    try:
        with open(path, encoding="utf-8") as f:
            return ((json.load(f) or {}).get("daily") or {}).get("date") or ""
    except (OSError, ValueError):
        return ""


def check(json_in):
    from hublib.config import _today_kst
    from hublib.health import check as find_problems, to_markdown
    with open(json_in, encoding="utf-8") as f:
        data = json.load(f)
    problems = find_problems({**data["board"], "ai_date": _ai_date()}, data["build"], _today_kst())
    os.makedirs(os.path.dirname(HEALTH_REPORT), exist_ok=True)
    with open(HEALTH_REPORT, "w", encoding="utf-8") as f:
        f.write(to_markdown(problems))
    for p in problems:
        print(f"[{'실패' if p['level'] == 'fail' else '경고'}] {p['msg']}")
    print(f"데이터 상태 검사 — 실패 {sum(p['level'] == 'fail' for p in problems)} · 경고 {sum(p['level'] == 'warn' for p in problems)}")
    return 1 if any(p["level"] == "fail" for p in problems) else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["collect", "render", "check", "all"], default="all")
    ap.add_argument("--src", default=".", help="리포트 탐색 루트 폴더")
    ap.add_argument("--files", nargs="*", help="명시적 파일 목록(선택)")
    ap.add_argument("--out", default="hub.html", help="허브 출력 파일")
    ap.add_argument("--json", default="knowledge_base.json", help="구조화 데이터 출력/입력")
    ap.add_argument("--template", default=None, help="허브 템플릿 경로(기본: 리포 루트 hub_template.html)")
    ap.add_argument("--index", default=None, help="아카이브 index.html 경로(허브 버튼 주입 대상)")
    args = ap.parse_args()

    if args.phase in ("collect", "all"):
        from hublib.collect import collect
        collect(src=args.src, files=args.files, json_out=args.json)
    if args.phase in ("render", "all"):
        from hublib.render import render
        render(json_in=args.json, out=args.out, template=args.template, index_path=args.index)
    if args.phase == "check":
        sys.exit(check(args.json))


if __name__ == "__main__":
    main()
