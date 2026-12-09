import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

STATIC_DIR = Path(__file__).resolve().parents[1] / "db_auto_router" / "webui" / "static"


def test_add_and_edit_automatically_test_connection():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(STATIC_DIR.parent))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    rows = []
    test_calls = []

    def row_payload(row):
        return {
            "dir": row["dir"], "name": row["name"], "code": row["code"], "type": row["type"],
            "url": row["url"], "user": row["user"], "schema": row.get("schema", ""),
            "default": row.get("default", 0), "confirm": row.get("confirm", 1),
            "has_password": bool(row.get("pwd")), "health": {"status": "unknown"},
        }

    def mock_api(route):
        path = route.request.url
        method = route.request.method
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources") and method == "GET":
            payload = {"ok": True, "data": [row_payload(row) for row in rows], "meta": {"total_rows": len(rows)}}
        elif path.endswith("/api/datasources") and method == "POST":
            row = route.request.post_data_json
            rows.append(row)
            payload = {"ok": True, "data": row_payload(row)}
        elif path.endswith("/api/datasources/update") and method == "POST":
            values = route.request.post_data_json
            for index, row in enumerate(rows):
                if row["dir"] == values["orig_dir"] and row["code"] == values["orig_code"]:
                    rows[index] = {**row, **values, "pwd": values.get("pwd") or row.get("pwd", "")}
                    break
            payload = {"ok": True, "data": row_payload(rows[0])}
        elif path.endswith("/api/datasources/test") and method == "POST":
            test_calls.append(route.request.post_data_json)
            payload = {"ok": True, "data": {"connected": True, "message": "连接成功"}}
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
            page.wait_for_function("document.querySelector('#toolbar-actions button') !== null")

            page.locator("#toolbar-actions button").first.click()
            page.locator("#f-dir").fill("D:/demo")
            page.locator("#f-name").fill("Demo")
            page.locator("#f-code").fill("demo_db")
            page.locator("#f-url").fill("127.0.0.1:3306")
            page.locator("#f-user").fill("root")
            page.locator("#f-pwd").fill("secret")
            page.locator("#dialog-save").click()
            page.wait_for_timeout(300)
            assert len(test_calls) >= 1
            assert test_calls[0]["ref_dir"] == "D:/demo"
            assert test_calls[0]["ref_code"] == "demo_db"
            assert test_calls[0]["pwd"] == "secret"

            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
            page.locator("#datasource-table tbody tr").click()
            page.locator("#toolbar-actions button").nth(1).click()
            page.locator("#f-url").fill("127.0.0.1:3307")
            page.locator("#dialog-save").click()
            page.wait_for_timeout(300)
            assert len(test_calls) >= 2
            assert test_calls[1]["ref_dir"] == "D:/demo"
            assert test_calls[1]["ref_code"] == "demo_db"
            assert test_calls[1]["url"] == "127.0.0.1:3307"
            assert test_calls[1]["pwd"] == ""
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
