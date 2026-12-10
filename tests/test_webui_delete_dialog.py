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


def test_delete_uses_styled_dialog_without_address(monkeypatch):
    server, thread = _serve_static()
    deleted = []

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources/delete"):
            deleted.append(route.request.post_data_json)
            payload = {"ok": True, "data": {"deleted": True}}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Web UI Demo", "code": "webui_demo",
                "type": "mysql", "url": "127.0.0.1:3306", "user": "root",
                "schema": "", "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        else:
            payload = {"ok": True, "data": []}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            page.add_init_script(
                """
                window.DATAPILOT_TOKEN = 'test-token';
                window.confirm = () => { throw new Error('native confirm must not be used'); };
                """
            )
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
            page.locator("#datasource-table tbody tr").click()
            page.get_by_role("button", name="删除", exact=True).click()
            page.wait_for_selector("#delete-dialog[open]")
            text = page.locator("#delete-dialog").inner_text()
            assert "Web UI Demo" in text
            assert "webui_demo" in text
            assert "127.0.0.1" not in text
            page.get_by_role("button", name="取消", exact=True).click()
            assert deleted == []

            page.get_by_role("button", name="删除", exact=True).click()
            page.get_by_role("button", name="确认删除", exact=True).click()
            page.wait_for_function("document.querySelector('#toast-root')?.textContent.includes('删除成功')")
            assert deleted == [{"dir": "*", "code": "webui_demo"}]
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
