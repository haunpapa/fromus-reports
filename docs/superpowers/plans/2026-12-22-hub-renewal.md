# 지식허브 리뉴얼 구현 계획

**Goal:** 메뉴 5개(오늘·내 종목·찾기·일정·복습)짜리, 매일 저녁 휴대폰에서 쓰는 허브로 바꾼다.
**Architecture:** collect(파싱·집계·시세) → `board.py`가 화면 전용 데이터 생성 → render가 해시 청크와 셸 배출. 셸은 `today` 청크만으로 첫 화면을 그리고 나머지는 메뉴 진입 시 받는다.
**Tech Stack:** Python 3.11, BeautifulSoup/lxml, 순수 JS(외부 스크립트 없음), pytest, Playwright.
**Spec:** `docs/superpowers/specs/2026-12-22-hub-renewal-design.md`

## Global Constraints
- 함수 50줄·파일 800줄 미만, 입력을 변경하지 않는다.
- 외부 스크립트 0개. `render`는 bs4·yfinance를 import하지 않는다.
- `core`·`glossary` 청크와 `/*KBURL*/` 마커 유지. 로컬 빌드 산출물은 커밋하지 않는다.
- 금액은 억원으로 통일하고, 등락 색은 상승 빨강·하락 파랑(국내 관례)을 쓴다.

## Review Focus
1. 연말에 뽑은 일정: `1/27(수)`는 이듬해, `2027년 1월 CES`는 날짜 없는 월 단위로 나와야 한다.
2. 수급 단위가 날마다 다르다: "조원(코스닥은 억원)"의 `−1,469억`이 1,469조로 읽히면 안 된다.
3. 리포트가 없는 날 허브를 열어도 지난 일정이 보이면 안 된다(브라우저 날짜로 계산).
4. 시세 원본이 실패한 날: 종목이 사라지거나 가짜 종목이 돌아오면 안 된다(커밋된 종목명 목록으로 대체).
5. 저장소가 막힌 브라우저(시크릿 모드): 관심 종목·퀴즈가 오류 없이 동작해야 한다.

## Tasks
### 1. 집계 대상과 날짜 정렬 바로잡기
- Modify `hublib/parse.py::discover` — `tests`, `_site`, `build`, 점으로 시작하는 폴더 제외(탐색 루트 자신은 예외).
- Modify `hublib/aggregate.py` — `principles[].last_seen`, `glossary` 정렬을 `sort_date`로 비교. `hublib/momentum.py::fetch_index_series`는 오늘까지 받는다.
- Test `tests/test_dates.py`

### 2. 수급·퀴즈·종목 등락 추출
- Create `hublib/extract.py` — `parse_flow(soup) -> dict | None` (`{unit, source, rows:[{market, who, amt}]}` 억원), `parse_quiz(soup) -> [{kicker, q, choices, answer, exp}]` (answer는 0부터), `parse_tickers(soup) -> [{name, pct, asof}]`.
- `parse_report`가 `flow`, `quiz`, `tickers`를 레코드에 싣는다. `hublib/cache.py`와 CI 캐시 키에 `extract.py`를 포함한다.
- Test `tests/test_extract.py`

### 3. 일정
- Create `hublib/agenda.py` — `parse_title(title, base: date) -> [{date|None, month|None, end, text}]`, `build_agenda(reports) -> {events, months, asof}`.
- Test `tests/test_agenda.py`

### 4. 종목 이름과 기록
- Create `hublib/stocknames.py` + `hublib/krx_names.json` — `NameBook(listing, etfs, extra)`, `resolve(raw) -> [(name, annotation)]`.
- Create `hublib/stockbook.py` — `build_stockbook(reports, chat, names) -> {index, detail}`.
- `aggregate(..., resolve=None)`로 `core`의 가짜 종목도 제거.
- Test `tests/test_stocknames.py`, `tests/test_stockbook.py`

### 5. 화면 데이터와 청크
- Create `hublib/board.py` — `build_board(reports, chat, quotes, names, build) -> {today, stocks, quotes, find, findold, quiz, coverage}`; `hublib/finder.py` — `build_find(reports, chat)`.
- Modify `hublib/split.py`, `hublib/render.py`, `hublib/schema.py`. 배포 청크는 `core, glossary, today, stocka~stockh, quotes, find, findold, quiz`. 쓰지 않게 된 `hublib/search.py`와 청크(`search`, `chat`, `stockchat`) 제거.
- Test `tests/test_board.py`, `tests/test_split.py`, `tests/test_phases.py`

### 6. 끊김 감시
- Create `hublib/health.py` — `check(board, build, today) -> [{level, key, msg}]`; `build_hub.py --phase check`는 fail이 있으면 종료 코드 1.
- Modify `.github/workflows/build.yml` — 배포 뒤 `freshness` job.
- Test `tests/test_board.py`(끊김 검사 포함)

### 7. 셸
- Rewrite `hub_template.html`, `hub/*.js`; `sw.js` 캐시 v6.
- Test `tests/e2e/*`

### 8. 검증·리뷰·문서
- 유닛·E2E·모바일 화면 확인, code-reviewer 반영, `README.md`와 허브 버튼 문구 갱신.
