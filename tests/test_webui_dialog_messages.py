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


def _open_edit_dialog(page, base_url):
    page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
    page.goto(f"{base_url}/static/index.html")
    page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
    page.locator("#datasource-table tbody tr").click()
    page.get_by_role("button", name="编辑", exact=True).click()
    page.wait_for_selector("#datasource-dialog[open]")


def test_connection_result_is_shown_inside_edit_dialog():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources/test"):
            payload = {"ok": True, "data": {"connected": True, "message": "连接成功"}}
        else:
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            _open_edit_dialog(page, f"http://127.0.0.1:{server.server_port}")
            page.locator("#dialog-test").click()
            page.wait_for_function("document.querySelector('#dialog-message')?.textContent.includes('连接成功')")
            assert "连接成功" in page.locator("#datasource-dialog #dialog-message").inner_text()
            assert page.locator("#dialog-test").evaluate("el => el.nextElementSibling.id") == "dialog-message"
            positions = page.evaluate("""() => {
              const button = document.querySelector('#dialog-test').getBoundingClientRect();
              const message = document.querySelector('#dialog-message').getBoundingClientRect();
              return {buttonRight: button.right, messageLeft: message.left,
                      buttonCenter: button.top + button.height / 2,
                      messageCenter: message.top + message.height / 2};
            }""")
            assert positions["messageLeft"] >= positions["buttonRight"]
            assert abs(positions["buttonCenter"] - positions["messageCenter"]) <= 2
            assert page.locator("#toast-root").inner_text() == ""
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_save_failure_is_shown_inside_edit_dialog():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources/update"):
            payload = {"ok": False, "error": {"code": "SAVE_FAILED", "message": "保存失败测试"}}
        else:
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            _open_edit_dialog(page, f"http://127.0.0.1:{server.server_port}")
            page.locator("#dialog-save").click()
            page.wait_for_function("document.querySelector('#dialog-message')?.textContent.includes('保存失败测试')")
            assert page.locator("#datasource-dialog").is_visible()
            assert page.locator("#toast-root").inner_text() == ""
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_edit_dialog_checkboxes_use_custom_style():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        else:
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 0, "has_password": True,
            }], "meta": {"total_rows": 1}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            _open_edit_dialog(page, f"http://127.0.0.1:{server.server_port}")
            checked = page.locator('input[name="default"]')
            unchecked = page.locator('input[name="confirm"]')
            checked_style = checked.evaluate("""el => {
              const s = getComputedStyle(el);
              return {appearance: s.appearance, width: s.width, height: s.height,
                      radius: s.borderRadius, background: s.backgroundColor};
            }""")
            unchecked_style = unchecked.evaluate("""el => {
              const s = getComputedStyle(el);
              return {appearance: s.appearance, width: s.width, height: s.height,
                      radius: s.borderRadius, background: s.backgroundColor};
            }""")
            assert checked_style["appearance"] == "none"
            assert checked_style["width"] == "16px"
            assert checked_style["height"] == "16px"
            assert checked_style["radius"] == "4px"
            assert checked_style["background"] == "rgb(37, 99, 235)"
            assert unchecked_style["appearance"] == "none"
            assert unchecked_style["background"] == "rgb(255, 255, 255)"
            body_metrics = page.locator("#datasource-dialog .dialog-body").evaluate(
                "el => ({scrollHeight: el.scrollHeight, clientHeight: el.clientHeight, overflowY: getComputedStyle(el).overflowY})"
            )
            assert body_metrics["scrollHeight"] <= body_metrics["clientHeight"] + 1
            assert body_metrics["overflowY"] == "visible"
            unchecked.check()
            assert unchecked.is_checked()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_edit_dialog_header_close_hides_dialog_and_can_reopen():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        else:
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            _open_edit_dialog(page, f"http://127.0.0.1:{server.server_port}")
            page.locator("#datasource-dialog .dialog-header button").click()
            assert page.locator("#datasource-dialog").evaluate("el => el.open") is False
            assert page.locator("#datasource-dialog").is_visible() is False
            page.get_by_role("button", name="编辑", exact=True).click()
            assert page.locator("#datasource-dialog").is_visible()
            page.locator("#datasource-dialog .dialog-footer button[data-close]").click()
            assert page.locator("#datasource-dialog").is_visible() is False
            page.get_by_role("button", name="编辑", exact=True).click()
            page.keyboard.press("Escape")
            assert page.locator("#datasource-dialog").is_visible() is False
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_add_dialog_marks_required_fields_with_red_asterisk():
    server, thread = _serve_static()
    created = []

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif route.request.method == "POST" and path.endswith("/api/datasources"):
            created.append(route.request.post_data_json)
            payload = {"ok": True, "data": {"saved": True}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function(
                "document.querySelector('#toolbar-actions button')?.textContent.includes('+ 添加')"
            )
            assert page.locator("#backend-status").count() == 0
            page.get_by_role("button", name="+ 添加", exact=True).click()
            page.wait_for_selector("#datasource-dialog[open]")

            for field in ("f-dir", "f-code", "f-url", "f-user"):
                marker = page.locator(f'label[for="{field}"] .required-mark')
                assert marker.inner_text() == "*"
                assert marker.evaluate("el => getComputedStyle(el).color") == "rgb(185, 28, 28)"

            for field in ("f-name", "f-type", "f-schema", "f-pwd"):
                assert page.locator(f'label[for="{field}"] .required-mark').count() == 0

            page.locator("#f-dir").fill("")
            page.locator("#f-code").fill("demo_db")
            page.locator("#f-url").fill("127.0.0.1:3306")
            page.locator("#dialog-save").click()
            page.wait_for_function(
                "document.querySelector('#dialog-message')?.textContent.includes('工作空间')",
                timeout=5000,
            )
            assert "工作空间" in page.locator("#dialog-message").inner_text()
            assert created == []

            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
