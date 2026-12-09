import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

STATIC_DIR = Path(__file__).resolve().parents[1] / "db_auto_router" / "webui" / "static"


def _serve_static():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(STATIC_DIR.parent))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _mock(route):
    path = route.request.url
    if path.endswith("/api/backend"):
        payload = {"ok": True, "data": {"kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test", "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False, "has_write_confirm": True}}
    elif path.endswith("/api/datasources"):
        payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
    else:
        payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
    route.fulfill(json=payload)


def test_theme_select_persists_and_applies_dark():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.route("**/api/**", _mock)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_selector("#theme-select")
            assert page.locator("#theme-select option").all_inner_texts() == ["跟随系统", "墨黑", "瓷白"]
            assert page.evaluate("document.documentElement.dataset.theme") == "light"

            page.locator("#theme-select").select_option("dark")
            page.wait_for_timeout(100)
            assert page.evaluate("document.documentElement.dataset.theme") == "dark"
            assert page.evaluate("localStorage.getItem('datapilot-theme')") == "dark"
            body_bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
            assert body_bg == "rgb(15, 23, 42)"

            page.reload()
            page.wait_for_selector("#theme-select")
            assert page.evaluate("document.documentElement.dataset.theme") == "dark"
            assert page.locator("#theme-select").input_value() == "dark"

            page.locator("#theme-select").select_option("light")
            page.wait_for_timeout(100)
            assert page.evaluate("document.documentElement.dataset.theme") == "light"
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(243, 246, 250)"
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_theme_system_follows_prefers_color_scheme():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
            page = context.new_page()
            page.route("**/api/**", _mock)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_selector("#theme-select")
            assert page.locator("#theme-select").input_value() == "system"
            assert page.evaluate("document.documentElement.dataset.theme") == "dark"
            context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
