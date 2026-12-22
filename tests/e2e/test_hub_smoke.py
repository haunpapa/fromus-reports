# -*- coding: utf-8 -*-
"""허브 셸 스모크 — 부트·메뉴·예전 주소·청크 지연 로딩·SW·새 데이터 알림. 실행: E2E_SITE_DIR=. python -m pytest tests/e2e -q

내용은 매일 바뀌므로 특정 문구가 아니라 실린 데이터(window.DATA)와 화면이 맞는지를 본다."""
import json
import os

import pytest

pytest.importorskip("playwright")   # 플러그인 없으면 모듈 전체 skip

IGNORED_CONSOLE = ("fonts.googleapis", "fonts.gstatic")   # 글꼴 서버가 막힌 환경 허용
MENUS = ("today", "mine", "trend", "find", "agenda", "review")


def boot(page, site_url, frag=""):
    """hub.html 을 열고 첫 화면이 그려질 때까지 기다린다. 콘솔 에러 목록을 돌려준다."""
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error"
            and not any(k in m.text for k in IGNORED_CONSOLE) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "hub.html" + frag)
    page.wait_for_selector(".view.active > *", timeout=30000)
    return errors


def boot_until_build_check(page, site_url):
    """앱은 뜨고 4초 뒤 version.json 을 한 번만 확인한다. 느린 서버에서는 boot() 가 끝나기 전에 지나가므로 먼저 기다리기 시작한다."""
    with page.expect_response("**/version.json*", timeout=30000):
        boot(page, site_url)


def without_sw(page):
    """서비스워커가 받는 요청은 page.route 로 막을 수 없다."""
    page.add_init_script("delete Navigator.prototype.serviceWorker")


def hold(page, pattern):
    """맞는 요청을 붙잡아 둔다. release() 를 부르면 그때 응답한다 — 느린 휴대폰 통신을 흉내 낸다."""
    held = []
    page.route(pattern, lambda r: held.append(r))

    def release():
        for r in held:
            r.continue_()
        page.unroute(pattern)
    return release


def loaded(page, chunk):
    return page.evaluate("c => performance.getEntriesByType('resource').some(r => r.name.includes('/kb.' + c + '.'))", chunk)


def test_boot_shows_latest_report_without_errors(page, site_url):
    errors = boot(page, site_url)
    assert page.locator("#view-today.active").count() == 1
    report = page.evaluate("DATA.report")
    assert page.locator("#view-today h1").inner_text().replace("\n", " ").strip()[:10] == report["headline"][:10]
    assert page.locator("#view-today .todo li").count() == len(report["actions"]["do"])
    assert errors == [], errors
    external = page.evaluate("[...document.scripts].filter(s => s.src && new URL(s.src, location.href).origin !== location.origin).length")
    assert external == 0, "외부 호스트 스크립트가 있음"


def test_boot_loads_only_the_first_screen_data(page, site_url):
    boot(page, site_url)
    assert loaded(page, "today")
    for chunk in ("core", "glossary", "trend", "find", "findold", "quiz", "stocka"):
        assert not loaded(page, chunk), f"첫 화면에서 {chunk} 를 받으면 안 된다"
    size = page.evaluate("performance.getEntriesByType('resource').find(r => r.name.includes('/kb.today.')).decodedBodySize")
    assert 0 < size < 500_000, f"today 가 너무 큼: {size}"


@pytest.mark.parametrize("menu", MENUS)
def test_every_menu_renders(page, site_url, menu):
    page.set_viewport_size({"width": 375, "height": 812})
    errors = boot(page, site_url)
    page.click(f'#nav a[data-nav="{menu}"]')
    page.wait_for_function("m => document.querySelector('#view-' + m).matches('.active') && document.querySelector('#view-' + m).innerText.length > 60", arg=menu, timeout=15000)
    assert page.locator("#nav a[aria-current]").get_attribute("data-nav") == menu
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "휴대폰에서 가로로 넘친다"
    assert page.evaluate("[...document.querySelectorAll('a[href]')].every(a => !/^javascript:/i.test(a.getAttribute('href')))")
    assert errors == [], errors


@pytest.mark.parametrize("old,view", [("home", "today"), ("strategy", "trend"), ("analytics", "trend"), ("stocks", "mine"), ("graph", "mine"),
                                      ("sectors", "trend"), ("sectors/로봇·피지컬AI", "trend"), ("chat", "find"), ("glossary/PER", "find"), ("verify", "today"), ("%E0%A4%A", "today"),
                                      ("__proto__", "today"), ("constructor", "today")])
def test_old_addresses_open_the_matching_screen(page, site_url, old, view):
    """북마크·카톡에 남은 예전 링크. 숨긴 검증 화면과 깨진 주소는 오늘로 간다."""
    errors = boot(page, site_url, "#" + old)
    assert page.locator(f"#view-{view}.active").count() == 1
    assert errors == [], errors


def test_missing_chunk_offers_retry(page, site_url):
    without_sw(page)
    page.route("**/kb.quiz.*", lambda r: r.abort())
    boot(page, site_url)
    page.click('#nav a[data-nav="review"]')
    page.wait_for_selector("#view-review [data-retry]", timeout=10000)
    page.unroute("**/kb.quiz.*")
    page.click("#view-review [data-retry]")
    page.wait_for_selector("#view-review .pick", timeout=10000)


def test_boot_failure_retries_once_then_explains(page, site_url):
    page.route("**/kb.today.*", lambda r: r.abort())
    page.goto(site_url + "hub.html")
    page.wait_for_selector("#fu-boot button", timeout=20000)
    assert "nosw=" in page.url, "옛 셸일 수 있으므로 새 셸로 한 번 다시 연다"
    assert "불러오지 못했습니다" in page.locator("#fu-boot").inner_text()


def test_service_worker_registers(page, site_url):
    boot(page, site_url)
    assert page.evaluate("navigator.serviceWorker.ready.then(r => !!r.active)")


@pytest.mark.parametrize("newer", [True, False])
def test_update_toast_only_when_data_changed(page, site_url, newer):
    """version.json 응답만 가로챈다(파일 무변경·병렬 안전)."""
    def answer(route):
        real = route.fetch().json()
        route.fulfill(json={**real, "today": "kb.today.0000000000.json" if newer else real["today"], "generated": "2099-01-01 00:00"})
    page.route("**/version.json*", answer)
    boot_until_build_check(page, site_url)
    page.wait_for_timeout(300)
    assert page.locator("#fu-toast").count() == (1 if newer else 0)


def test_boot_timing_recorded(page, site_url):
    """성능 회귀 관찰용 — build/e2e_timing.json 에 남긴다. 단언은 느슨하게."""
    boot(page, site_url)
    timing = page.evaluate("""({ready_ms: Math.round(performance.getEntriesByName('fu:app-ready')[0].startTime),
                               dom_nodes: document.getElementsByTagName('*').length})""")
    os.makedirs("build", exist_ok=True)
    with open("build/e2e_timing.json", "w", encoding="utf-8") as f:
        json.dump(timing, f)
    assert timing["ready_ms"] < 15000 and timing["dom_nodes"] < 1500


# ── 배포가 매일 바뀌어 생기는 일 ──

def test_file_gone_after_deploy_opens_the_new_shell_once(page, site_url):
    """어제 셸이 가리키는 파일은 오늘 배포에서 사라진다. 안내만 띄우면 '다시 불러오기'도 소용없으므로 새 셸로 옮겨 간다."""
    without_sw(page)
    page.route("**/kb.quiz.*", lambda r: r.continue_() if "nosw=" in page.url else r.fulfill(status=404, body="gone"))
    boot(page, site_url)
    page.click('#nav a[data-nav="review"]')
    page.wait_for_selector("#view-review .pick", timeout=15000)
    assert "nosw=" in page.url and page.url.endswith("#review")


def test_missing_file_in_the_current_build_does_not_loop(page, site_url):
    without_sw(page)
    loads = []
    page.on("framenavigated", lambda f: loads.append(f.url) if "#" not in f.url or "nosw=" in f.url else None)
    page.route("**/kb.quiz.*", lambda r: r.fulfill(status=404, body="gone"))
    boot(page, site_url)
    page.click('#nav a[data-nav="review"]')
    page.wait_for_selector("#view-review [data-retry]", timeout=15000)
    page.click("#view-review [data-retry]")
    page.wait_for_timeout(700)
    assert page.locator("#view-review [data-retry]").count() == 1 and len({u.split("#")[0] for u in loads}) == 2, loads


def test_app_left_open_overnight_notices_the_new_build(page, site_url):
    boot_until_build_check(page, site_url)
    assert page.locator("#fu-toast").count() == 0
    page.route("**/version.json*", lambda r: r.fulfill(status=200, content_type="application/json", body='{"today": "kb.today.0000000000.json"}'))
    page.evaluate("lastBuildCheck = 0; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_selector("#fu-toast", timeout=5000)
