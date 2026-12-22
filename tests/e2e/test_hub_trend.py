# -*- coding: utf-8 -*-
"""종목 주가 그래프와 흐름 화면 — 회원이 날짜를 고르고 섹터·원칙·관점을 따라가 본다."""
import pytest

pytest.importorskip("playwright")

from tests.e2e.test_hub_smoke import boot, without_sw   # noqa: E402

STOCK = "삼성전자"


def _open_stock(page, site_url, name=STOCK):
    errors = boot(page, site_url, f"#stock/{name}")
    page.wait_for_selector("#stockRows .entry", timeout=15000)
    if name == STOCK and not page.locator("#pxChart").count():
        pytest.skip("시세를 받지 않은 빌드")
    return errors


def _open_trend(page, site_url, frag=""):
    errors = boot(page, site_url, "#trend" + frag)
    page.wait_for_function("!document.querySelector('#view-trend .loading')", timeout=15000)
    return errors


# ── 종목 그래프 ──

def test_chart_ends_at_the_price_on_the_top_line(page, site_url):
    """같은 화면의 시세와 그래프 끝이 서로 다른 값이면 둘 다 믿을 수 없다."""
    errors = _open_stock(page, site_url)
    got = page.evaluate("""async n => { const px = (await loadChunk('stock' + shardOf(n)))[n].px, q = (await loadChunk('quotes'));
      return {day: px.d[px.d.length - 1], last: px.v[px.v.length - 1], quote: q.kr[n][0], asof: q.asof}; }""", STOCK)
    if got["day"] == got["asof"]["date"] and got["asof"]["intraday"] is False:
        assert got["last"] == got["quote"]
    assert errors == [], errors


def test_picking_a_day_shows_its_close_and_opens_its_records(page, site_url):
    _open_stock(page, site_url)
    page.click('#pxChart [data-range="all"]')
    page.focus("#pxChart .chart-area")
    page.keyboard.press("Home")
    first = page.evaluate("async n => { const p = (await loadChunk('stock' + shardOf(n)))[n].px; return [fmtDate(p.d[0]), p.v[0].toLocaleString('ko-KR') + '원']; }", STOCK)
    read = page.locator("#pxChartRead")
    assert first[0] in read.inner_text() and first[1] in read.inner_text()
    while not read.locator("[data-goto-day]").count():
        page.keyboard.press("ArrowRight")
    day = read.locator("[data-goto-day]").get_attribute("data-goto-day")
    page.click('[data-kind="news"]')
    read.locator("[data-goto-day]").click()
    section = page.locator(f'#stockRows [data-d="{day}"]')
    assert section.count() == 1, "25개씩 끊어 보여 주는 옛 기록도 그날까지 펼친다"
    assert page.get_attribute('[data-kind="all"]', "aria-pressed") == "true"
    assert 0 <= section.bounding_box()["y"] < page.viewport_size["height"], "그날 기록이 화면에 보여야 한다"


def test_chart_follows_the_finger_and_says_the_value(page, site_url):
    _open_stock(page, site_url)
    area = page.locator("#pxChart .chart-area")
    box = area.bounding_box()
    page.mouse.move(box["x"] + 1, box["y"] + 60)
    page.mouse.down()
    assert area.get_attribute("aria-valuenow") == "0" and "원" in area.get_attribute("aria-valuetext")
    page.mouse.move(box["x"] + box["width"] - 1, box["y"] + 60)
    page.mouse.up()
    assert area.get_attribute("aria-valuenow") == area.get_attribute("aria-valuemax")
    assert page.locator("#pxChart .chart-cross").is_visible()


def test_marks_add_up_to_the_records(page, site_url):
    """주말에 나온 채팅 기록은 다음 거래일에 붙는다. 마지막 거래일 뒤의 기록을 그날 것이라고 하면 안 된다."""
    _open_stock(page, site_url)
    total, marked = page.evaluate("""async n => { const d = (await loadChunk('stock' + shardOf(n)))[n];
      return [d.rows.filter(r => r.d >= d.px.d[0] && r.d <= d.px.d[d.px.d.length - 1]).length, marksOf(d.rows, d.px.d).reduce((a, m) => a + (m ? m.n : 0), 0)]; }""", STOCK)
    assert total == marked
    late = page.evaluate("marksOf([{d: '2026-12-22'}, {d: '2026-12-20'}, {d: '2026-12-18'}], ['2026-12-18', '2026-12-21'])")
    assert late == [{"n": 1, "day": "2026-12-18"}, {"n": 1, "day": "2026-12-20"}]


def test_clicked_day_stays_while_the_mouse_goes_to_the_button(page, site_url):
    _open_stock(page, site_url)
    area = page.locator("#pxChart .chart-area")
    box = area.bounding_box()
    page.mouse.move(box["x"] + box["width"] * .3, box["y"] + 60)
    hovered = area.get_attribute("aria-valuenow")
    page.mouse.move(box["x"] + box["width"] * .8, box["y"] + 60)
    assert area.get_attribute("aria-valuenow") != hovered, "누르기 전에는 마우스를 따라다닌다"
    page.mouse.down()
    page.mouse.up()
    picked = area.get_attribute("aria-valuenow")
    page.mouse.move(box["x"] + 5, box["y"] + 5, steps=8)
    assert area.get_attribute("aria-valuenow") == picked


def test_browser_back_key_is_not_taken_by_the_chart(page, site_url):
    _open_stock(page, site_url)
    area = page.locator("#pxChart .chart-area")
    now = area.get_attribute("aria-valuenow")
    area.dispatch_event("keydown", {"key": "ArrowLeft", "altKey": True})
    assert area.get_attribute("aria-valuenow") == now


def test_peers_lead_to_another_stock(page, site_url):
    _open_stock(page, site_url)
    peer = page.locator("#view-stock .chip").first
    name = page.evaluate("async n => (await loadChunk('stock' + shardOf(n)))[n].peers[0][0]", STOCK)
    assert name in peer.inner_text()
    peer.click()
    page.wait_for_function("n => document.querySelector('#view-stock h1').innerText === n", arg=name)


def test_stock_without_prices_still_shows_records(page, site_url):
    without_sw(page)

    def no_px(route):
        res = route.fetch()
        body = {n: {k: v for k, v in d.items() if k != "px"} for n, d in res.json().items()}
        route.fulfill(response=res, json=body)
    page.route("**/kb.stock*", no_px)
    errors = boot(page, site_url, f"#stock/{STOCK}")
    page.wait_for_selector("#stockRows .entry", timeout=15000)
    assert page.locator(".chart").count() == 0 and errors == [], errors


# ── 흐름 ──

def test_index_switches_and_ends_with_the_report_value(page, site_url):
    errors = _open_trend(page, site_url)
    names = page.locator("#indices .seg button").all_inner_texts()
    assert names[:2] == ["코스피", "코스닥"]
    last = page.evaluate("TREND.indices.slice(0, 2).map(i => indexFmt(i.n)(i.v[i.v.length - 1]))")
    read = page.locator("#idxChartRead")
    assert last[0] in read.inner_text()
    page.click('[data-index="코스닥"]')
    assert last[1] in read.inner_text() and last[0] not in read.inner_text()
    assert errors == [], errors


def test_sector_list_opens_cards_with_source(page, site_url):
    errors = _open_trend(page, site_url)
    row = page.locator("#sectors .row-main").first
    name = row.locator(".name").inner_text()
    row.click()
    page.wait_for_function("n => document.querySelector('#view-trend h1').innerText === n", arg=name)
    assert page.locator("#view-trend .cols li").count() == page.evaluate("Math.min(COLS_N, TREND.months.length)")
    assert page.locator("#view-trend .entry .src").count() > 0
    shown = page.locator("#view-trend .entry").count()
    page.click('[data-more="cards"]')
    assert page.locator("#view-trend .entry").count() > shown
    assert page.evaluate("$$('#view-trend .entry').indexOf(document.activeElement)") == shown, "늘어난 첫 항목에서 이어 읽는다"
    page.go_back()
    page.wait_for_selector("#sectors")
    assert errors == [], errors


def test_every_stock_sector_link_has_a_page(page, site_url):
    """종목 화면의 섹터 이름을 눌렀는데 빈 화면이 나오면 안 된다."""
    _open_trend(page, site_url)
    missing = page.evaluate("""async () => { const known = new Set(TREND.sectors.map(s => s.t)), out = new Set();
      for (const c of SHARDS) for (const d of Object.values(await loadChunk('stock' + c) || {})) d.sectors.filter(s => !known.has(s)).forEach(s => out.add(s));
      return [...out]; }""")
    assert missing == []


def test_unknown_sector_offers_search_and_does_not_run_html(page, site_url):
    errors = _open_trend(page, site_url, "/<img src=x onerror=window.pwned=1>")
    page.wait_for_selector("#view-trend .empty .btn")
    assert page.evaluate("window.pwned") is None and errors == [], errors


def test_leader_principles_and_views(page, site_url):
    errors = _open_trend(page, site_url, "/대표님")
    assert page.locator(".principle").count() == 8
    page.click(".principle summary >> nth=0")
    assert page.locator(".principle[open] .entry .src").first.is_visible()
    months = page.locator("#views [data-month]")
    if months.count() > 1:
        months.nth(1).click()
        month = months.nth(1).get_attribute("data-month")
        wanted = page.evaluate("m => [...new Set(TREND.views.filter(v => v.d.startsWith(m)).slice(0, VIEWS_N).map(v => fmtDay(v.d)))]", month)
        assert page.locator("#viewsBody h3").all_inner_texts() == wanted
    if page.locator('[data-more="views"]').count():
        shown = page.locator("#viewsBody .entry").count()
        page.click('[data-more="views"]')
        assert page.locator("#viewsBody .entry").count() > shown
    assert errors == [], errors


def test_trend_failure_offers_retry(page, site_url):
    without_sw(page)
    page.route("**/kb.trend.*", lambda r: r.abort())
    boot(page, site_url, "#trend")
    page.wait_for_selector("#view-trend [data-retry]", timeout=10000)
    page.unroute("**/kb.trend.*")
    page.click("#view-trend [data-retry]")
    page.wait_for_selector("#sectors .row", timeout=10000)


@pytest.mark.parametrize("frag", ["", "/대표님", "/반도체·메모리"])
def test_trend_fits_a_narrow_phone(page, site_url, frag):
    page.set_viewport_size({"width": 320, "height": 640})
    _open_trend(page, site_url, frag)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "좁은 휴대폰에서 가로로 넘친다"
