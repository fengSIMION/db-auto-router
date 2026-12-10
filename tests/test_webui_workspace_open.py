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


def test_workspace_cell_double_click_opens_dir_not_browser():
    server, thread = _serve_static()
    open_requests = []
    rows = [{
        "dir": "D:/workspace/alpha", "name": "Alpha CRM", "code": "alpha_db",
        "type": "mysql", "url": "127.0.0.1:3306", "user": "root", "schema": "",
        "default": 1, "confirm": 1, "has_password": True,
    }]

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {"kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test", "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False, "has_write_confirm": True}}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": rows, "meta": {"total_rows": 1}}
        elif path.endswith("/api/workspace/open"):
            open_requests.append(route.request.post_data_json)
            payload = {"ok": True, "data": {"dir": "D:/workspace/alpha"}}
        elif "/api/browse/" in path:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")

            workspace_cell = page.locator("#datasource-table tbody tr td").nth(1)
            assert workspace_cell.evaluate("el => getComputedStyle(el).cursor") == "pointer"
            workspace_cell.dblclick()
            page.wait_for_timeout(300)
            assert open_requests == [{"dir": "D:/workspace/alpha"}]
            assert page.locator("#browser-dialog").evaluate("el => el.open") is False

            page.locator("#datasource-table tbody tr td").nth(3).dblclick()
            page.wait_for_selector("#browser-dialog[open]")
            assert len(open_requests) == 1
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
