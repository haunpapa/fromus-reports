# -*- coding: utf-8 -*-
"""허브 기능 — 할 일 체크·종목 담기·종목 기록·찾기·일정·복습·원문 열기. 회원이 실제로 하는 일을 그대로 해 본다."""
import json

import pytest

pytest.importorskip("playwright")

from tests.e2e.test_hub_smoke import boot, hold, loaded, without_sw   # noqa: E402

STOCK = "삼성전자"


def _seed(page, **store):
    """화면을 열기 전 localStorage 를 채운다(새로고침 때는 덮어쓰지 않는다)."""
    page.add_init_script(f"for (const [k, v] of Object.entries({json.dumps(store, ensure_ascii=False)})) if (localStorage.getItem(k) === null) localStorage.setItem(k, v);")


def _store(page, key):
    return page.evaluate("k => JSON.parse(localStorage.getItem(k))", key)


# ── 오늘 ──

def test_done_checkbox_survives_reload(page, site_url):
    boot(page, site_url)
    if not page.evaluate("DATA.report.actions.do.length"):
        pytest.skip("오늘 리포트에 할 일이 없다")
    page.check(".todo input >> nth=0")
    assert "1개 했어요" in page.locator("#doneTally").inner_text() or "모두" in page.locator("#doneTally").inner_text()
    page.reload()
    page.wait_for_selector(".todo input")
    assert page.is_checked(".todo input >> nth=0")


def test_flow_switches_investor_and_matches_data(page, site_url):
    boot(page, site_url)
    streak = page.evaluate("DATA.flow.streak")
    if not streak:
        pytest.skip("수급표가 없는 기간")
    if streak["days"] > 1:
        assert f"외국인 {streak['days']}일째" in page.locator(".flow-title").inner_text()
    assert page.locator(".flow-plot .bar").count() == page.evaluate("DATA.flow.days.length")
    page.click('[data-who="기관"]')
    assert page.locator(".flow-title").inner_text().startswith("기관")
    page.hover(".flow-plot .bar >> nth=-1")
    assert "원" in page.locator("#flowTip").inner_text() or "없음" in page.locator("#flowTip").inner_text()


def test_broken_storage_does_not_break_the_screen(page, site_url):
    """예전 버전이나 다른 도구가 남긴 이상한 값."""
    _seed(page, **{"fu-watch": '{"a":1}', "fu-done": "[]", "fu-quiz": "not json", "fu-recent-q": "5"})
    errors = boot(page, site_url)
    for menu in ("mine", "find", "review"):
        page.click(f'#nav a[data-nav="{menu}"]')
        page.wait_for_function("m => document.querySelector('#view-' + m).innerText.length > 60", arg=menu)
    assert errors == [], errors


def test_ongoing_event_reads_the_same_on_both_screens(page, site_url):
    boot(page, site_url)
    page.evaluate("""() => { const day = n => new Date(Date.now() + 9 * 36e5 + n * 864e5).toISOString().slice(0, 10);
      DATA.agenda.events = [{date: day(-2), end: day(1), until: false, items: ['G20 정상회의'], desc: '', id: ''}]; renderToday(); renderAgenda(); }""")
    assert page.locator(".next .dday").inner_text() == "진행 중" == page.locator(".event .dday").text_content()


# ── 내 종목 ──

def test_watchlist_from_the_old_hub_is_kept(page, site_url):
    _seed(page, **{"fu-watch": json.dumps([f"stock:{STOCK}", "sector:반도체"])})
    boot(page, site_url, "#mine")
    assert page.locator("#mineList .name").all_inner_texts() == [STOCK]
    page.click(f'#mineList [data-watch="{STOCK}"]')
    assert _store(page, "fu-watch") == ["sector:반도체"], "예전 섹터 항목은 지우지 않는다"


def test_stock_saved_under_an_old_name_keeps_its_record(page, site_url):
    """예전 허브는 '삼성SDS'로 담았다. 지금 이름의 기록으로 이어지고, 빼기도 된다."""
    _seed(page, **{"fu-watch": json.dumps(["stock:하닉", "stock:SK하이닉스", "sector:반도체"])})
    boot(page, site_url, "#mine")
    assert page.locator("#mineList .name").all_inner_texts() == ["SK하이닉스"]
    page.click('#mineList [data-watch="SK하이닉스"]')
    assert _store(page, "fu-watch") == ["sector:반도체"]


def test_add_stock_by_nickname_then_see_it_today(page, site_url):
    boot(page, site_url, "#mine")
    page.fill("#addStock", "하닉")
    page.click('#suggest [data-watch="SK하이닉스"]')
    assert _store(page, "fu-watch") == ["stock:SK하이닉스"]
    page.click('#nav a[data-nav="today"]')
    page.wait_for_selector("#myNews .row")
    assert "SK하이닉스" in page.locator("#myNews .row").first.inner_text()
    page.wait_for_function("/원/.test(document.querySelector('#myNews .row-q').innerText)", timeout=10000)


def test_stock_page_rows_filters_and_paging(page, site_url):
    errors = boot(page, site_url, "#stocks/하닉")
    page.wait_for_selector("#stockRows .entry", timeout=15000)
    assert page.locator("#view-stock h1").inner_text() == "SK하이닉스"
    shown = page.locator("#stockRows .entry").count()
    page.click("#moreRows")
    assert page.locator("#stockRows .entry").count() > shown
    page.click('[data-kind="chat"]')
    assert page.locator("#stockRows .src").count() == 0, "채팅 기록에는 원문 리포트가 없다"
    assert errors == [], errors


def test_every_stock_is_found_in_its_shard(page, site_url):
    """화면(JS)과 빌드(Python)의 조각 나누기 계산이 같아야 한다."""
    boot(page, site_url)
    missing = page.evaluate("""async () => {
      const shards = {}; for (const c of SHARDS) shards[c] = await loadChunk('stock' + c) || {};
      return DATA.stocks.map(s => s.n).filter(n => !shards[shardOf(n)][n]); }""")
    assert missing == []


def test_unknown_stock_explains_and_does_not_run_html(page, site_url):
    errors = boot(page, site_url, "#stock/<img src=x onerror=window.pwned=1>")
    page.wait_for_selector("#view-stock .empty")
    assert page.evaluate("window.pwned") is None and errors == []


# ── 늦게 온 데이터 ──

def test_late_quotes_do_not_move_the_reader(page, site_url):
    page.set_viewport_size({"width": 375, "height": 700})
    without_sw(page)
    _seed(page, **{"fu-watch": json.dumps([f"stock:{STOCK}"])})
    release = hold(page, "**/kb.quotes.*")
    boot(page, site_url)
    page.evaluate("window.scrollTo(0, 600)")
    release()
    page.wait_for_function("QUOTES !== null", timeout=10000)
    page.wait_for_timeout(200)
    assert page.evaluate("window.scrollY") > 500, "읽던 자리에서 맨 위로 튀었다"


def test_late_stock_does_not_replace_the_one_being_read(page, site_url):
    without_sw(page)
    boot(page, site_url)
    other = page.evaluate("n => DATA.stocks.map(s => s.n).find(x => shardOf(x) !== shardOf(n))", STOCK)
    release = hold(page, f"**/kb.stock{page.evaluate('n => shardOf(n)', STOCK)}.*")
    page.evaluate("n => { location.hash = stockHref(n); }", STOCK)
    page.wait_for_selector("#view-stock .loading")
    page.evaluate("n => { location.hash = stockHref(n); }", other)
    page.wait_for_selector("#stockRows .entry", timeout=15000)
    release()
    page.wait_for_function("n => loadChunk('stock' + shardOf(n)).then(() => true)", arg=STOCK)
    page.wait_for_timeout(200)
    assert page.locator("#view-stock h1").inner_text() == other and page.evaluate("stockState.name") == other


def test_back_returns_to_the_place_that_was_read(page, site_url):
    page.set_viewport_size({"width": 375, "height": 700})
    boot(page, site_url, f"#stock/{STOCK}")
    page.wait_for_selector("#stockRows .entry", timeout=15000)
    page.click('#nav a[data-nav="agenda"]')
    page.click('#nav a[data-nav="agenda"]')                 # 지금 화면의 메뉴를 한 번 더 — 뒤로 가기 위치를 망가뜨리면 안 된다
    page.go_back()
    page.wait_for_selector("#view-stock.active #stockRows .entry")
    page.evaluate("window.scrollTo(0, 900)")
    page.click('#nav a[data-nav="agenda"]')
    page.wait_for_selector("#view-agenda.active")
    page.click('#nav a[data-nav="agenda"]')
    page.go_back()
    page.wait_for_selector("#view-stock.active #stockRows .entry")
    page.wait_for_function("window.scrollY > 800", timeout=5000)


# ── 원문 ──

def test_source_opens_in_place_and_back_closes_it(page, site_url):
    boot(page, site_url, f"#stock/{STOCK}")
    page.wait_for_selector("#stockRows [data-report]", timeout=15000)
    page.locator("#stockRows [data-report]").first.click()
    page.wait_for_selector("#reportModal.open iframe")
    page.go_back()
    page.wait_for_selector("#reportModal:not(.open)", state="attached")
    assert page.locator("#view-stock.active").count() == 1 and page.locator("#rmBody iframe").count() == 0
    page.locator("#stockRows [data-report]").first.click()
    page.wait_for_selector("#reportModal.open iframe")
    page.keyboard.press("Escape")
    page.wait_for_selector("#reportModal:not(.open)", state="attached")
    assert page.locator("#view-stock.active").count() == 1


def test_forward_reopens_the_source(page, site_url):
    boot(page, site_url, f"#stock/{STOCK}")
    page.wait_for_selector("#stockRows [data-report]", timeout=15000)
    page.locator("#stockRows [data-report]").first.click()
    page.wait_for_selector("#reportModal.open iframe")
    page.go_back()
    page.wait_for_selector("#reportModal:not(.open)", state="attached")
    page.go_forward()
    page.wait_for_selector("#reportModal.open iframe", timeout=5000)
    page.reload()
    page.wait_for_selector("#reportModal.open iframe", timeout=15000)
    page.click("#rmClose")
    page.wait_for_selector("#reportModal:not(.open)", state="attached")
    assert page.locator("#view-stock.active").count() == 1


# ── 찾기 ──

def test_leaving_right_after_typing_keeps_the_new_address(page, site_url):
    boot(page, site_url, "#find")
    page.evaluate("""() => { const q = document.querySelector('#q'); q.value = '금리'; q.dispatchEvent(new Event('input')); location.hash = '#agenda'; }""")
    page.wait_for_timeout(500)
    assert page.evaluate("location.hash") == "#agenda" and page.locator("#view-agenda.active").count() == 1


def test_old_records_failure_is_said_plainly(page, site_url):
    without_sw(page)
    page.route("**/kb.findold.*", lambda r: r.abort())
    boot(page, site_url, "#find/금리")
    page.wait_for_function("document.querySelector('#findScope').innerText.includes('불러오지 못했습니다')", timeout=10000)
    page.click('[data-fkind="용어"]')
    scope = page.locator("#findScope").inner_text()
    assert "불러오지 못했습니다" in scope and "불러오는 중" not in scope


def test_find_filters_highlights_and_keeps_address(page, site_url):
    errors = boot(page, site_url, "#find")
    assert page.locator("#findResults [data-report]").count() > 0, "빈 검색창에는 최근 리포트를 보인다"
    page.fill("#q", "금리")
    page.wait_for_selector("#findResults .entry mark", timeout=15000)
    page.click('[data-fkind="용어"]')
    page.wait_for_function("[...document.querySelectorAll('#findResults .hits .entry-by')].every(e => e.innerText.includes('용어 풀이'))")
    page.keyboard.press("Enter")
    assert page.evaluate("decodeURIComponent(location.hash)") == "#find/금리"
    assert errors == [], errors


def test_find_results_are_newest_first_and_include_old_records(page, site_url):
    boot(page, site_url, "#find/삼성전자")
    page.wait_for_function("findAll && document.querySelectorAll('#findResults .entry').length", timeout=20000)
    dates = page.evaluate("searchFind('삼성전자', 'all').map(i => i.d)")
    assert dates == sorted(dates, reverse=True) and loaded(page, "findold")
    assert page.locator('#findResults .chip[href^="#stock/"]').count() == 1


def test_find_without_match_says_so(page, site_url):
    boot(page, site_url, "#find/존재하지않는낱말쀍")
    page.wait_for_selector("#findResults .empty", timeout=20000)


def test_find_remembers_recent_words(page, site_url):
    boot(page, site_url, "#find")
    page.fill("#q", "환율")
    page.press("#q", "Enter")
    page.wait_for_selector("#findResults .entry", timeout=15000)
    page.fill("#q", "")
    page.wait_for_selector("#findResults .chip")
    assert page.locator("#findResults .chip").first.inner_text() == "환율"


# ── 일정 ──

def test_past_events_disappear_as_days_pass(page, site_url):
    """빌드가 며칠 멈춰도 지난 일정이 '다가오는 일정'으로 남지 않는다."""
    boot(page, site_url, "#agenda")
    events = page.evaluate("DATA.agenda.events")
    if not events:
        pytest.skip("일정 없음")
    last = max(e["end"] or e["date"] for e in events)
    page.clock.set_fixed_time(f"{last}T03:00:00Z")
    page.evaluate("renderAgenda()")
    assert page.locator(".event").count() == sum((e["end"] or e["date"]) >= last for e in events)
    page.clock.set_fixed_time("2099-01-01T00:00:00Z")
    page.evaluate("renderAgenda()")
    assert page.locator(".event").count() == 0 and page.locator("#view-agenda .empty").count() == 1


# ── 복습 ──

def test_wrong_answer_comes_back_until_solved(page, site_url):
    errors = boot(page, site_url, "#review")
    page.wait_for_selector(".pick")
    assert page.is_disabled('[data-round="wrong"]')
    page.click('[data-round="latest"]')
    answer = page.evaluate("round.items[0].answer")
    page.click(f'[data-choice="{0 if answer else 1}"]')
    assert "틀렸습니다" in page.locator(".answer").inner_text()
    page.click("[data-quit]")
    page.click('[data-round="wrong"]')
    page.click(f'[data-choice="{answer}"]')
    page.click("[data-next]")
    assert "1문제를 맞혔습니다" in page.locator("#view-review h1").inner_text()
    page.click("[data-quit]")
    assert page.is_disabled('[data-round="wrong"]') and errors == []


# ── 공통 ──

def test_theme_choice_is_remembered(page, site_url):
    boot(page, site_url)
    before = page.get_attribute("html", "data-theme")
    page.click("#themeBtn")
    after = page.get_attribute("html", "data-theme")
    page.reload()
    page.wait_for_selector(".view.active > *")
    assert before != after == page.get_attribute("html", "data-theme")


def test_verify_screen_still_works_when_unhidden(page, site_url):
    """숨김 결정(2026-08-23)은 유지하되, 켜면 바로 열리도록 코드가 살아 있는지 본다."""
    boot(page, site_url)
    has = page.evaluate("loadChunk('core').then(c => !!(c.verify && c.verify.enabled))")
    if not has:
        pytest.skip("검증 데이터 없는 빌드(VERIFY_SKIP)")
    page.evaluate("renderVerifyView()")
    page.wait_for_selector("#view-verify .v-score", state="attached", timeout=15000)


# ── 시세 기준일 ──

def test_quote_labels_say_what_the_price_is(page, site_url):
    """장중 값을 종가라고 적지 않고, ETF 는 자기 날짜를 적고, 못 읽은 등락률은 0% 로 꾸미지 않는다"""
    quotes = {"asof": {"date": "2026-12-21", "intraday": False}, "listed": 2, "kr": {STOCK: [178900, -3.61], "등락모름": [5000, None]},
              "etf_asof": {"date": "2026-12-22", "intraday": True}, "etf": {"KODEX 200": [80160, -2.73]},
              "us": {"엔비디아": [135.68, -4.07, "2026-12-22", "$", True], "애플": [210, 1, "2026-12-22", "$", True], "키옥시아": [9296, -3.4, "2026-12-22", "¥", False]}}
    without_sw(page)
    page.route("**/kb.quotes.*", lambda route: route.fulfill(json=quotes))
    boot(page, site_url)
    def shown(name):
        page.evaluate("n => { location.hash = stockHref(n); }", name)
        page.wait_for_function("n => QUOTES && document.querySelector('#view-stock h1')?.textContent === n && !document.querySelector('#view-stock .loading')", arg=name)
        return " ".join(page.inner_text(".stock-q").split())
    assert shown(STOCK).endswith("12월 21일 종가") and "3.61%" in shown(STOCK)
    assert shown("KODEX 200").endswith("12월 22일 장중")
    assert "%" not in shown("등락모름")
    assert shown("엔비디아").endswith("12월 22일 장중") and shown("키옥시아").endswith("12월 22일 종가")
    assert page.evaluate("quoteNote()") == "시세는 국내 12월 21일 종가, 해외 12월 22일 장중 기준입니다."
    assert page.evaluate("[quoteOf('엔비디아').usual, quoteOf('키옥시아').usual]") == [True, False], "대표 기준과 다른 종목만 따로 적는다"
    page.evaluate("QUOTES = {...QUOTES, asof: {date: '2026-12-21', intraday: null}}")
    page.evaluate("location.hash = '#mine'")
    assert shown(STOCK).endswith("12월 21일")
    page.evaluate("QUOTES = {...QUOTES, asof: {date: '', intraday: null}}")
    page.evaluate("location.hash = '#mine'")
    page.fill("#addStock", "KODEX")
    assert "KODEX 200" in page.inner_text("#suggest")
    assert page.evaluate("quoteNote()") == "시세는 해외 12월 22일 장중 기준입니다. 국내 시세는 기준일을 확인하지 못했습니다."


def test_quote_date_is_shown_before_any_stock_is_saved(page, site_url):
    without_sw(page)
    boot(page, site_url)
    page.evaluate("location.hash = '#mine'")
    page.wait_for_function("QUOTES && document.querySelector('#popular .row')")
    note = page.evaluate("quoteNote()")
    assert note and note in page.inner_text("#popular"), "담은 종목이 없어도 며칠 자 시세인지 보인다"
    page.click("#popular .star")
    assert page.inner_text("#view-mine").count(note) == 1, "담으면 담은 종목 위에 한 번만 적는다"
