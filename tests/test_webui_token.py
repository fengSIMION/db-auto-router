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


def _mock_api(route):
    path = route.request.url
    if path.endswith("/api/backend"):
        payload = {
            "ok": True,
            "data": {
                "kind": "sqlite",
                "desc": "SQLite test",
                "desc_short": "SQLite test",
                "fingerprint": 1,
                "fingerprint_text": "test",
                "can_refresh": False,
                "has_write_confirm": True,
            },
        }
    else:
        payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
    route.fulfill(json=payload)


def test_desktop_mode_waits_for_delayed_pywebview_bridge():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", _mock_api)
            page.add_init_script(
                """
                setTimeout(() => {
                  window.pywebview = {
                    api: { get_session_token: async () => 'test-token' }
                  };
                  window.dispatchEvent(new CustomEvent('pywebviewready'));
                }, 300);
                """
            )
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html?desktop=1")
            page.wait_for_function(
                "document.querySelector('#toolbar-actions button')?.textContent.includes('+ 添加')",
                timeout=5000,
            )
            assert "+ 添加" in page.locator("#toolbar").inner_text()
            assert page.locator("#backend-status").count() == 0
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_webview_mode_uses_injected_token_without_pywebview_bridge():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", _mock_api)
            page.add_init_script(
                """
                window.DATAPILOT_NATIVE = true;
                window.DATAPILOT_TOKEN = 'native-token';
                """
            )
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html?desktop=1")
            page.wait_for_function(
                "document.querySelector('#toolbar-actions button')?.textContent.includes('+ 添加')",
                timeout=5000,
            )
            assert "+ 添加" in page.locator("#toolbar").inner_text()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_browser_mode_still_uses_injected_token():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", _mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function(
                "document.querySelector('#toolbar-actions button')?.textContent.includes('+ 添加')",
                timeout=5000,
            )
            assert page.locator("#backend-status").count() == 0
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
