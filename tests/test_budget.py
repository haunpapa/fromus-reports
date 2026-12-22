# -*- coding: utf-8 -*-
"""kb 출력 크기 예산 — KB_BUDGET_CHECK=1 일 때만(렌더 직후 cwd 의 kb.*.json). 초과는 경고이지 실패가 아니다.
실패 조건은 '첫 화면 청크(today)가 예산의 2배' 뿐 — 데이터가 자라도 휴대폰 첫 화면 전송을 지킨다."""
import glob
import os
import re

import pytest

# 2026-12 실측(today 0.10 · 종목 조각 최대 1.13 · find 1.05 · findold 1.86 · quiz 0.35 · quotes 0.14 · core 1.47 · glossary 1.05)의 약 두 배
BUDGET_MB = {"today": 0.25, "quotes": 0.3, "trend": 0.8, "quiz": 0.8, "find": 2.0, "findold": 4.0, "core": 3.0, "glossary": 2.0,
             **{f"stock{letter}": 2.5 for letter in "abcdefgh"}}


@pytest.mark.skipif(os.environ.get("KB_BUDGET_CHECK") != "1", reason="KB_BUDGET_CHECK=1 일 때만")
def test_kb_chunks_within_budget():
    files = glob.glob("kb.*.json")
    assert files, "렌더 산출물 없음 — build_hub.py --phase render 먼저"
    lines, hard_fail = [], []
    for p in sorted(files):
        m = re.match(r"kb\.([a-z]+)\.[0-9a-f]+\.json$", os.path.basename(p))
        if not m:
            continue
        name, mb = m.group(1), os.path.getsize(p) / 1e6
        budget = BUDGET_MB.get(name)
        flag = "" if budget is None or mb <= budget else " ⚠ 예산 초과"
        lines.append(f"| {name} | {mb:.2f} MB | {budget or '-'} MB |{flag}")
        if name == "today" and mb > budget * 2:
            hard_fail.append(f"today {mb:.2f}MB > {budget * 2}MB")
    os.makedirs("build", exist_ok=True)
    with open("build/report.md", "a", encoding="utf-8") as f:
        f.write("\n### 크기 예산\n\n| 청크 | 실제 | 예산 |\n|---|---|---|\n" + "\n".join(lines) + "\n")
    assert not hard_fail, hard_fail
