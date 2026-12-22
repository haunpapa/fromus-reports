# fromus-reports

프롬어스 투자 커뮤니티의 데일리/위클리 리포트와 카카오톡 대화를 모아, 회원이 저녁에 휴대폰으로 여는
지식허브(`hub.html`)로 제공하는 정적 사이트. 메뉴는 여섯 개다.

| 메뉴 | 하는 일 |
|---|---|
| 오늘 | 최신 데일리의 핵심 한 줄, 할 일·하지 말 것·지켜볼 것, 다음 일정, 투자자별 수급, 내 종목 소식 |
| 내 종목 | 담은 종목의 시세와 최근 한 줄. 종목마다 주가 그래프(그날 기록 수와 함께), 함께 나온 종목, 리포트·채팅방·뉴스 기록을 날짜순으로 |
| 흐름 | 지수, 섹터마다 최근 20편 가운데 다룬 편수와 달마다의 비율, 대표님이 되풀이해 말한 원칙과 날짜별 관점 |
| 찾기 | 리포트·대표님 말·용어를 한 번에, 최신순으로 |
| 일정 | 다가오는 것만. 지난 일정은 보는 날짜 기준으로 빠진다 |
| 복습 | 데일리 퀴즈. 틀린 문제만 다시 풀기 |

담은 종목·체크한 할 일·퀴즈 기록·최근 검색어는 각자의 브라우저(localStorage)에만 저장된다.

## 아키텍처

```
카카오톡 CSV(수동 export, 여러 방 가능)
  └─ generator/refresh.sh → update_archive.py ─→ chat_kb.json (방별 병합, 로컬 실행·커밋)
reports/daily·weekly/*.html (수동 작성·커밋)
  └─ CI(.github/workflows/build.yml — main push 또는 KST 월~금 07:30 크론)
       ├─ build_index.py                → index.html (아카이브 목록)
       ├─ build_hub.py --phase collect  → knowledge_base.json (파싱·집계·시세·모멘텀·chat 병합·콜 검증 — 배포하지 않는 중간 산출물)
       ├─ ai_digest.py                  → ai_digest.json (AI 위클리·데일리·종목 사유·뉴스 분류, 시크릿 있을 때만)
       ├─ build_hub.py --phase render   → hub.html(셸) + hub.app.<hash>.js(hub/*.js concat)
       │                                  + kb.<조각>.<hash>.json + version.json + feed.json
       └─ build_hub.py --phase check    → build/health.md (데이터가 끊겼으면 종료 코드 1)
  └─ GitHub Pages (Actions artifact 배포 — 산출물은 커밋하지 않음)
```

카카오톡 생성기(`generator/`)의 사용법·다방 병합 주의는 [generator/README.md](generator/README.md) 참고.

빌더 로직은 `hublib/` 패키지에 있다:

| 모듈 | 책임 |
|---|---|
| `hublib/config.py` | 공통 상수·타소노미(종목 별칭/섹터 테마/원칙 버킷)·시간 헬퍼 |
| `hublib/parse.py` | 리포트 HTML 파싱·정규화 (BeautifulSoup) |
| `hublib/cache.py` | 리포트 파싱 증분 캐시 (파일 sha1 기준) |
| `hublib/extract.py` | 리포트 원문에서 수급표·퀴즈·상단 시세 줄·제목 줄 추출 (`parse.py` 가 부른다) |
| `hublib/krx.py` | 거래소 시세 파일 읽기 — 값이 든 가장 최근 날짜를 찾고, 마감 뒤 값인지 가린다 |
| `hublib/collect.py` | `collect` 단계 — 파싱·집계·시세·채팅 병합·검증·화면 데이터를 순서대로 엮는다 |
| `hublib/board.py` | **화면이 읽는 데이터** 조립(흐름은 `trend.py`). 아래 `agenda`·`stockbook`·`finder`·`quotes` 의 결과를 모은다 |
| `hublib/agenda.py` | 일정 문장에서 날짜를 읽어 날짜별·월별로 정리 |
| `hublib/stocknames.py`·`krx_names.json` | 종목 칸의 글자를 확정된 종목명으로. 거래소 목록을 못 받은 날은 json 목록을 쓴다 |
| `hublib/stockbook.py` | 종목별 기록(카드·본문·채팅)과 목록 색인 |
| `hublib/finder.py` | 찾기 색인 — 리포트·대표님·용어 |
| `hublib/quotes.py` | 국내(거래소·ETF)·해외 종가와 기준일 |
| `hublib/charts.py` | 종목 그래프의 일별 종가 — 네이버 일봉과 거래소 날짜별 파일을 맞춰 공식 종가를 고른다 |
| `hublib/trend.py` | 흐름 화면 — 섹터 편수·지수·원칙의 근거 발언·날짜별 관점 |
| `hublib/textkit.py` | 글 자르기·사람 이름 표기 |
| `hublib/health.py` | 데이터 끊김 검사 |
| `hublib/aggregate.py` | 종목·섹터·이벤트·용어 집계 (`core` 조각 — 리포트 제작 스킬과 검증이 읽는다) |
| `hublib/momentum.py` | 지수 시계열·시장 모멘텀 (yfinance/KRX) — 종목별 future 타임아웃, 히스토리 보강 병렬 수집 |
| `hublib/verify.py` | 채팅 콜 추출·판정·집계 + 가격 수집(8워커 병렬)/증분 캐시 |
| `hublib/whatsnew.py` | 전일 빌드 대비 "오늘 달라진 것" |
| `hublib/ai_summary.py` | AI 요약(위클리·데일리 3줄·종목 사유·뉴스 neutral 플래그) + 증분 캐시·실패 센티널 |
| `hublib/evidence.py` | 종목 사유의 근거 고르기 — 카드에 함께 묶였을 뿐 설명에 이름이 안 나오는 종목은 AI 에 묻지 않고, 화면에도 이유를 싣지 않는다 |
| `hublib/ai_prompts.py` | AI 프롬프트 문구 (로직 diff 와 분리) |
| `hublib/schema.py` | knowledge_base 최소 스키마 검사 — 셸이 빈 화면으로 죽는 키 누락을 빌드에서 잡는다 |
| `hublib/split.py` | render 출력 분할 — 조각 이름과 내용, AI 요약 붙이기 (순수 함수) |
| `hublib/feed.py` | JSON Feed 1.1 생성 |
| `hublib/render.py` | `render` 단계 — 조각·앱 JS 해시 배출, 셸 마커 채우기, index 허브 버튼 주입 |
| `hub/*.js` | 허브 셸 앱 코드 — 파일명 숫자 순서로 concat 해 내용 해시 파일 `hub.app.<hash>.js` 로 배출한다. `hub_template.html` 의 `/*APPSRC*/` 마커에 그 경로가, `<!--APPPRELOAD-->`·`<!--KBPRELOAD-->` 마커에 preload 링크가 들어간다. **화면은 템플릿이 아니라 `hub/*.js` 에서 고친다**(스타일은 템플릿의 `<style>`) |

## 로컬 빌드

```bash
pip install -r requirements.txt
python build_hub.py --phase all --src . --out hub.html --json knowledge_base.json
python build_hub.py --phase check
python -m http.server 8000   # → http://localhost:8000/hub.html
```

`--phase collect` 는 파싱·네트워크가 필요한 무거운 단계, `--phase render` 는
`knowledge_base.json`(+`ai_digest.json`) 만 읽어 셸을 만드는 가벼운 단계(bs4/yfinance 불필요)다.
AI 요약까지 넣으려면 CI 와 같은 순서로 `collect` → `python ai_digest.py` → `render` 를 실행한다.

### 환경 변수

| 변수 | 용도 | 기본값 |
|---|---|---|
| `ANTHROPIC_API_KEY` | `ai_digest.py` 의 API 키 (CI Secret). 없으면 AI 요약을 생략한다 | — |
| `AI_DIGEST_MODEL` | AI 요약 모델 | `claude-sonnet-5-6` |
| `AI_DIGEST_EFFORT` | AI 요약 `output_config.effort` (Sonnet 5.6 은 thinking 을 끌 수 없어 effort 로 조절한다 — thinking 토큰이 `max_tokens` 에 포함된다) | `medium` |
| `SITE_BASE_URL` | `feed.json` 절대 URL 기준 (CI Variable). 없으면 상대 URL | — |
| `VERIFY_SKIP` | `1` 이면 검증 레이어 가격 수집을 건너뛴다 (테스트 네트워크 격리) | — |
| `QUOTES_SKIP` | `1` 이면 종목 시세와 그래프 자료를 받지 않는다. 화면은 리포트에 적힌 등락으로 대신하고 그래프는 빠진다 | — |
| `MARKET_MOMENTUM_AUTO_INSTALL` | FinanceDataReader 누락 시 런타임 pip 설치 여부. CI 는 `0`(누락 시 모멘텀 생략) | `1` |
| `MARKET_MOMENTUM_MAX_STOCKS` | 모멘텀 계산 종목 상한 | `140` |
| `MARKET_MOMENTUM_HISTORY_STOCKS` | 히스토리 정밀 보강 종목 수. 화면이 쓰지 않아 CI 도 기본값을 쓴다 | `0` |
| `MARKET_MOMENTUM_STOCK_TIMEOUT` | 종목당 데이터 소스 타임아웃(초) | `7` |
| `KB_BUDGET_CHECK` | `1` 이면 `tests/test_budget.py` 가 kb 청크 크기 예산을 검사한다 | — |
| `E2E_SITE_DIR` | E2E 가 서빙할 폴더. 없으면 e2e 를 skip 한다 | — |

## 테스트

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ generator/test_parse.py -q --ignore=tests/e2e
```

```bash
# 셸 JS 스모크 (렌더 후) — pytest-xdist 로 4워커 병렬
python -m playwright install chromium
E2E_SITE_DIR=. python -m pytest tests/e2e -q -n 4
```

- `tests/e2e/test_hub_smoke.py` — 부트·메뉴 여섯 개·예전 주소·조각 지연 로딩·불러오기 실패와 재시도·SW·새 데이터 알림·
  배포로 옛 파일이 사라졌을 때 새 화면으로 옮겨 가기.
- `tests/e2e/test_hub_features.py` — 할 일 체크, 종목 담기(예전 허브에서 담은 것 포함), 종목 기록, 찾기, 일정 경과, 틀린 문제, 원문 열기와 뒤로·앞으로 가기,
  늦게 온 데이터가 읽던 화면을 건드리지 않는지.
- `tests/e2e/test_hub_trend.py` — 그래프에서 날짜를 골라 그날 기록으로 가기, 그래프 끝과 시세가 같은지, 섹터·원칙·관점, 자료를 못 받았을 때.

  내용은 매일 바뀌므로 문구가 아니라 **실린 데이터와 화면이 맞는지**를 본다. 그날 데이터가 없는 항목은 skip 한다.
- CI 는 유닛 → kb 크기 예산(`KB_BUDGET_CHECK=1`, 경고만·`today` 2배 초과 시 실패) → E2E 순으로 돈다.

## CI

- 트리거: main push(`reports/`·`chat_kb.json`·빌더·`hub/`·`sw.js`·`tests/e2e/`·워크플로·`requirements*.txt` 변경),
  크론 `30 22 * * 0-4`(KST 월~금 07:30 — 주말은 금요일과 같은 데이터라 생략), 수동 실행.
- job 타임아웃 20분 (2026-09 기준 실행 시간은 배포 포함 약 1분 30초~2분 40초).
- 의존성은 `requirements*.txt` 로 단일화하고 setup-python pip 캐시를 쓴다. CI 에서 런타임 pip 설치는 금지다.
  Playwright 브라우저는 `playwright` 버전(핀: `requirements-dev.txt`)을 키로 캐시한다.
- 롤링 캐시 4종(가격·거래소 종가·kb 요약·AI)은 restore/save 를 분리해 **테스트가 깨진 날에도 당일 수집분을 저장**한다.

### 데이터 끊김 검사

2026-07~12 에 리포트 형식이 바뀌면서 수급·일정이 다섯 달 넘게 비어 있었는데도 빌드는 매일 성공이었다. 그래서 `--phase check` 가
최신 데일리에서 수급·할 일·퀴즈·제목·일정을 읽었는지, 다가오는 일정·종목 카드·찾기 색인이 최신인지, 흐름 화면의 섹터와 관점이 따라오는지 본다.

- 하루 빠지면 **경고**(원문에 없었을 수 있다), 사흘 이어지거나 읽지 못한 리포트가 있으면 **실패**.
- 실패여도 배포는 그대로 하고, 배포 뒤 `freshness` job 이 워크플로를 실패로 끝내 메일이 가게 한다. 내용은 Job Summary 에 있다.
- 시세·그래프 자료·AI 요약·채팅 자료·대표님 관점이 오래된 것은 경고만 한다. 다만 국내 종목 대부분의 등락률이 비었거나 0% 이면 원본 형식이 바뀐 것으로 보고 **실패**.

### 국내 시세의 기준일

거래소 시세 원본(`fdr_krx_data_cache`)은 거래일 아침에 값 없는 파일로 만들어지고 오후와 밤에 채워진다. 그래서 값이 든 가장 최근 파일을 쓰고 그 파일의 날짜를 적는다.

- 마감 뒤에 만든 파일은 가격 칸에 시간외 가격이 든 날이 있다. 그런 파일은 시가총액 ÷ 주식수(공식 종가)로 바로잡는다.
- **종가**: 시간외 가격이 들어 있던 파일이거나, 시가총액 상위 종목의 거래량이 그날 최종 거래량까지 찬 파일. **장중**: 그 전에 만들어진 파일(저녁에 배포해도 오후 값이면 장중이다). 확인하지 못하면 날짜만 적는다.
- ETF 는 빌드한 순간의 값이라 기준일(`etf_asof`)이 따로 있다.
- 해외 시세(야후 일봉)도 장이 열려 있으면 현재가가 들어온다. 시장마다 마감 시각이 지났는지 보고 종목별로 장중·종가를 적는다(`quotes.SESSIONS`). 선물은 지난 일봉과 오늘 값의 월물이 달라, 등락률을 같은 월물의 전일 종가로 구한다.

### 그래프의 종가

- 네이버 일봉은 빠진 날이 없고 액면분할이 반영돼 있지만 야간 거래 가격이 섞여 공식 종가와 자주 다르다. 거래소 날짜별 파일은 공식 종가지만
  빠지거나 비었거나 장중에 만들어진 날이 있다. 일봉을 뼈대로 두고 파일로 바로잡되, 분할·권리락 전 구간은 일봉을 그대로 쓴다(`charts._settle`).
- 야후의 공식 종가와 견주면 0.2% 넘게 다른 날이 네이버 그대로는 27%, 맞춘 뒤에는 1% 안팎이다(감자·병합을 야후가 반영하지 않은 종목은 뺀 수치, 2026-12-23 에 120종목). 남은 것은 대부분 두 원본이 함께 틀린 09-07 이다. 마지막 날은 시세표와 같은 값이다.
- 국내·해외 모두 **장이 끝난 날만** 싣는다. 선물(원유·금·구리)은 월물이 바뀌는 날 값이 끊겨 그리지 않고, ETF 도 그리지 않는다.
- 지난 거래소 파일은 `build/krx_closes.json.gz` 에 저장해 다시 받지 않는다(최근 3일만 새로 받는다).

### 섹터 나누기

카드 **제목**으로 나눈다. `config.SECTOR_THEME` 은 본문의 간접 언급 집계에도 쓰이고, 흔한 말('부품'·'엔비디아')은 제목에만 쓰는 `TITLE_THEME` 에 둔다.
'자동차 · 로봇' 처럼 여럿을 적은 제목은 두 섹터 모두에 센다(`stockbook.sector_themes`). 새 섹터 제목이 흐름 화면에 안 보이면 `TITLE_THEME` 에 낱말을 더한다. 수급·시황 카드는 섹터로 세지 않는다.

## knowledge_base.json 스키마 (v3)

`build.schema` 필드로 버전을 표기한다. **키 추가는 하위호환(마이너)**,
**키 의미 변경·삭제는 `schema` 증가**로 관리한다. 배포되는 것은 이 파일이 아니라 `hublib/split.py` 가 나눈 조각이다.

| 조각 | 내용 | 받는 때 |
|---|---|---|
| `today` | 오늘 화면, 일정, 종목 색인, 리포트 목록 | 첫 화면 |
| `stocka`~`stockh` | 종목별 기록(`rows`·`news`·`sectors`·`peers`)과 그래프 자료 `px`(`d` 날짜·`v` 종가·해외만 `c` 통화 기호). 이름의 코드포인트 합 ÷ 8 의 나머지로 고른다(`stockbook.shard_of` = `hub/05_data.js` `shardOf`) | 종목을 열 때 |
| `quotes` | 시세표 — `kr`(거래소, `asof`)·`etf`(`etf_asof`)·`us`(종목마다 날짜와 장중 여부). `intraday` 는 참=장중, 거짓=종가, null=확인 못 함 | 내 종목을 볼 때 |
| `trend` | 흐름 화면 — `months`·`sectors`·`indices`·`principles`·`views` | 흐름을 열 때 |
| `find`·`findold` | 찾기 색인(최근 90일·그 이전) | 찾기를 열 때 |
| `quiz` | 퀴즈 | 복습을 열 때 |
| `core`·`glossary` | 아래 집계 데이터 | 화면은 쓰지 않는다. **리포트 제작 스킬(`fromus-report` 의 `kb_context.py`)이 배포본에서 읽으므로 이름과 필드를 유지한다** |

최상위 키:

| 키 | 설명 |
|---|---|
| `build` | 빌드 메타: `schema`, `generated`(KST), `reports/daily/weekly` 수, `from/to`, `index_source`("yfinance"\|"report"), `market_momentum`, `aliases`(소문자 별칭→정규 종목명, C3), `parse_errors`(읽지 못한 리포트), (실패 시)`chat_merge_error`·`verify_error`·`whats_new_error`·`schema_warnings` |
| `reports` | 파싱된 리포트 레코드 배열 (type/date/id/sections·insights 등) |
| `board` | 화면 데이터 — `today`·`stocks`·`quotes`·`trend`·`find`·`findold`·`quiz`·`coverage`(끊김 검사 입력). 필드는 `hublib/board.py`·`stockbook.py`·`charts.py`·`trend.py`·`finder.py` 의 설명글 참고 |
| `stocks` | 종목별 집계 (name/count/mentions/sectors/themes/targets/market_momentum) |
| `sectors` | 섹터테마별 집계 (theme/names/stocks/mentions/market_momentum) |
| `supply_days` | 날짜별 스마트머니(수급) TOP |
| `stance` | 데일리 대표 스탠스(headline/quote/points) |
| `principles` | 살아있는 전략 원칙 버킷 |
| `glossary` | 용어·개념 정의 |
| `events` | 포착된 이벤트 |
| `sentiment` | 일자별 센티멘트 점수 |
| `series` | 지수 시계열(코스피/코스닥/나스닥) |
| `chat` | 카카오톡 온톨로지 병합분(종목·뉴스·목표가·관계망 등, `merge_hub.py`) |
| `ai_digest` | AI 요약 (`ai_digest.py` 산출물, 없으면 null) — `digest`(위클리) + `daily:{date,lines[3]}` + `stock_reasons:{종목:{text,as_of}}` + `news_flags:{url:"neutral"\|"relevant"}` (C6). render 가 `neutral` 뉴스를 종목 화면에서 뺀다. 데일리·위클리 요약은 기준일이 최신 리포트와 같을 때만 오늘 화면에 붙는다. `news_flags` 는 **Batches API 2단계**로 채운다 — 오늘 빌드가 제출하고 다음 빌드가 수거한다(비용 50% 절감, 하루 지연 수용, 2일 넘게 수거가 안 되면 잠금 해제, SDK 가 없으면 동기 호출로 폴백) |
| `verify` | 채팅 방향성 발화의 사후 성과 검증 (`hublib/verify.py`) — `meta`/`summary`/`stocks`/`calls`. 봇·무벤치마크 종목 제외, 발화 **다음 거래일 종가** 진입, 거래일 기준 h5/h20/h60, **지수 대비 초과수익**이 1차 지표. 수집 실패 시 `{"enabled": false}` |
| `verify.report` | 리포트 **수급 포착 언급**(`stocks[].mentions[].source=="수급"`)을 강세 콜로 본 별도 코호트 (C4). `meta.cohort=="report"`, `excluded.no_ticker`(US·비상장 제외). 채팅 코호트와 **절대 합산하지 않는다** |
| `verify.themes` | 리포트 코호트의 테마별 집계 `[{theme, cohort:"report", calls, h5/h20/h60}]` (C4) |
| `verify.stocks[].series` | 종목 주가 시계열 `[[date, close]]` — 거래일 5일 간격 다운샘플 + 마지막 점(≤80점). 두 코호트 모두 (C4) |
| `whats_new` | 전일 빌드 대비 변화 (`hublib/whatsnew.py`, C5) — `since`/`new_stocks`/`surging`/`new_calls`/`new_targets`/`new_reports`. 첫 빌드·같은 기준일이면 `null` |
| `recent_from`·`recent_reports`·`window_days` | 최근 집계 윈도우 메타 |

### 그 밖의 산출물·캐시

| 파일 | 설명 |
|---|---|
| `hub.app.<hash>.js` | 셸 앱 JS (`hub/*.js` concat). 내용 해시 파일명이라 코드가 바뀐 날만 재다운로드된다 |
| `version.json` | `{core, today, generated}` — 셸이 `?nosw=` 로 SW 를 우회해 새 빌드를 감지할 때 쓴다 |
| `feed.json` | JSON Feed 1.1 (`hublib/feed.py`) — 최근 리포트 30건 + 오늘 달라진 것. 절대 URL 은 CI Variable `SITE_BASE_URL` 이 있을 때만 |
| `build/parse_cache.json` | 리포트 파싱 캐시 (CI 키 `parse-cache-`) |
| `build/price_cache.json` | 검증 레이어 일봉 캐시 (CI 키 `price-cache-v1-`) |
| `build/kb_summary.json` | what's new 의 전일 요약 (CI 키 `kb-summary-`) |
| `build/ai_cache.json` | AI 증분 요약 캐시 (CI 키 `ai-cache-v1-`). 못 쓰는 답(형식 오류·거절·잘림)은 센티널로 남겨 3회 연속이면 7일간 재호출하지 않는다 — 크레딧·키·통신 오류는 세지 않고 다음 빌드에서 바로 다시 시도한다(뉴스 분류 배치에는 이 횟수 제한이 없다). 뉴스 배치의 pending 상태도 여기 둔다. 파일에 `model` 마커가 있어 `AI_DIGEST_MODEL` 이 바뀌면 위클리·데일리·종목 사유 키만 버리고(종목 사유는 빌드당 30개씩 재생성) 뉴스 플래그·pending 배치는 유지한다 |
| `build/health.md`·`build/report.md`·`build/e2e_timing.json` | 데이터 끊김 검사·kb 크기·E2E 타이밍 — CI Job Summary 로 출력 |

## 주의

- `index.html`/`hub.html`/`hub.app.*.js`/`knowledge_base.json`/`ai_digest.json`/`kb.*.json`/`version.json`/`feed.json` 은
  CI 산출물이며 커밋하지 않는다(`.gitignore`). 소스는 `reports/`·`chat_kb.json` 과 빌더 코드다.
- `knowledge_base.json`(≈22MB)은 collect→render 사이의 중간 산출물이다. 클라이언트는 `kb.*.json` 청크만 받으므로
  **Pages 에 배포하지 않는다**.
- `trade.html` 은 별도 레포(korea-trade-dashboard)에서 CI가 동기화하며, 실패 시 리포 내 스냅샷을 유지한다.
- 카카오톡 원문은 실명을 포함한 채(`public=False`) 공개 배포한다. 익명화는 사용자 결정으로 범위에서 뺐다
  (PR #4, 2026-08-23). `generator/chat_to_kb.py --public` 로 정제본을 만들 수는 있다.
- `verify` 는 **종목 단위만** 집계한다. 발화자별 적중률·랭킹은 의도적으로 만들지 않는다
  (표본이 얇고 커뮤니티 리스크가 이익보다 크다). `calls[].sources[].sharer` 는 근거 표시용이다.
- 검증 대상 콜은 강세 편향이 크다(강세 132 · 약세 14, 2026-08-17 기준). 사실상
  **강세 의견의 초과수익 검증**이며 허브 화면에도 그렇게 명시한다.
- **검증 화면은 숨겨져 있다** — `hub/23_verify.js` 의 `VERIFY_TAB_HIDDEN = true`(리포트 코호트 h20 판정이 너무 얇다).
  `verify` 데이터는 계속 빌드되고, `false` 로 바꾸면 `#verify` 주소로 열린다.
- 채팅 **목표가**는 화면은 물론 배포되는 `core` 조각과 `feed.json` 에도 싣지 않는다(2026-08-23 결정). 리포트 원문에 적힌 목표가는 그대로 둔다.
- 색은 뜻이 정해져 있다. 형광펜(노랑)은 담은 종목·한 일·지금 메뉴·찾은 낱말, 빨강·파랑은 오르고 내린 것에만 쓴다. 그래프의 선은 먹색, 편수·횟수 막대는 초록이다.
- `hub/*.js` 는 한 파일로 이어 붙으므로 모듈끼리 이름이 겹치면 오류 없이 뒤엣것이 이긴다. `tests/test_split.py` 가 겹친 이름을 잡는다.
- 로컬에서 verify 를 건너뛰려면 `VERIFY_SKIP=1` — `tests/test_phases.py` 가 이 값으로
  네트워크를 격리한다.
- 셸에는 **서드파티 JS 가 없다**.
- 서비스워커(`sw.js`, 캐시 `fu-hub-v6`): 셸은 stale-while-revalidate, 해시 파일(`kb.*.json`·`hub.app.*.js`)은 cache-first,
  `/reports/` 는 별도 캐시 `fu-reports-v1` 에 FIFO 30건 상한. 캐시 구조를 바꾸면 버전을 올려 activate 에서 구캐시를 정리한다.
- 주소: `#today` `#mine` `#stock/<이름>` `#trend` `#trend/<섹터>` `#trend/대표님` `#find/<낱말>` `#agenda` `#review`. 별칭(`#stock/하닉`)과 예전 주소(`#stocks/<이름>`·`#home`·`#glossary/…` 등)는
  `hub/10_router.js` 의 `LEGACY` 가 새 화면으로 옮긴다.

## 변경 이력

| PR / 커밋 | 머지 | 내용 |
|---|---|---|
| [#1](https://github.com/haunpapa/fromus-reports/pull/1) | 2026-05-30 | 지식 허브 추가 — `build_hub.py`·`hub_template.html`, 아카이브 빌드와 `build.yml` 통합 |
| [#2](https://github.com/haunpapa/fromus-reports/pull/2) | 2026-06-19 | 카카오톡 채팅 온톨로지 ↔ 허브 결합 — `merge_hub.py` 비파괴·멱등 병합, 종목 카드 💬 채팅 근거 |
| [#3](https://github.com/haunpapa/fromus-reports/pull/3) | 2026-07-04 | 셸/데이터 분리(hub.html 5.3MB → 146KB 셸) · Pages artifact 배포 · `hublib/` 분리 · collect/render 2단계 · 파싱 증분 캐시 · 서비스워커 |
| [#4](https://github.com/haunpapa/fromus-reports/pull/4) | 2026-07-05 | 여러 카톡방 통합 아카이브 — 방별 최신 스냅샷 verbatim + fold 병합 (`generator/`) |
| [#5](https://github.com/haunpapa/fromus-reports/pull/5) | 2026-08-17 | 성과 검증 레이어 — 채팅 콜 vs 실제 주가(거래일 h5/h20/h60, 지수 대비 초과수익), `hublib/verify.py` |
| `50f1fe0`·`ca093f0`·`7746953` (main 직접) | 2026-08-23 | 허브 개선 기반·Track A·B — `hub/*.js` 모듈 분리, kb 청크 분할, 검색 2.0, 종목 상세, what's new, `feed.json`, AI 데일리·종목 사유, 리포트 코호트 검증. 이어서 검증 탭 숨김·채팅 목표가 제거(`83b931c`) |
| `28e8653`…`6a1db0e` (main 직접) | 2026-09-02 | 성능 병목 13건 — `knowledge_base.json` 배포 제외, 검색 `hay` 제거(search 청크 −39%), 가격 수집 병렬화, CI 캐시·pip 정비, AI 실패 센티널, kb.core preload, 웹폰트 비블로킹 (CI build job 4m14s → 2m27s) |
| [#6](https://github.com/haunpapa/fromus-reports/pull/6) | 2026-09-02 | 성능 후속 8건 — Chart.js 제거(인라인 SVG), 앱 JS 해시 분리, SW 리포트 캐시 상한, E2E `-n 4`, 모멘텀 future 타임아웃·병렬화, 생성기 단일 패스, 뉴스 Batches API, AI 단계별 예외 격리 |
| 허브 리뉴얼 | 2026-12 | 메뉴 9개 → 5개(오늘·내 종목·찾기·일정·복습). 끊겨 있던 수급·일정·종목 기록 복구, 종목명 확정(거래소 목록), 시세·기준일 표시, 데이터 끊김 검사, 스키마 v3. 관계망·분석·섹터 순위·채팅 목록 화면은 없앴다 |
| 흐름 메뉴·주가 그래프 | 2026-12-23 | 리뉴얼에서 빠졌던 섹터 추이·지수·대표님 원칙과 관점을 흐름 메뉴로, 주가 그래프와 함께 나온 종목을 종목 화면으로. 제목만으로 못 나누던 섹터 카드 정리 |
