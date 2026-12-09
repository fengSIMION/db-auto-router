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


def test_double_selects_first_table_and_shows_schema_in_90_percent_dialog():
    server, thread = _serve_static()
    preview_calls = []
    long_comment = "这是一条很长的订单表注释，用于验证列表宽度不足时能够自适应截断而不会撑破布局"

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        elif path.endswith("/api/browse/tables"):
            payload = {"ok": True, "data": [
                {"table_name": "orders", "table_comment": long_comment},
                {"table_name": "users", "table_comment": "用户表"},
            ], "meta": {"total_rows": 2}}
        elif path.endswith("/api/browse/schema"):
            payload = {"ok": True, "data": {"columns": [
                {"field": "id", "comment": "主键", "type": "bigint"},
                {"field": "order_no", "comment": "订单号", "type": "varchar(64)"},
            ]}}
        elif path.endswith("/api/browse/ddl"):
            payload = {"ok": True, "data": {"ddl": "CREATE TABLE `orders` (\n  `id` bigint\n);", "dialect": "mysql", "source": "native"}}
        elif path.endswith("/api/browse/preview"):
            preview_calls.append(route.request.post_data_json)
            payload = {"ok": True, "data": {
                "columns": ["id", "order_no"], "data": [{"id": 1, "order_no": "A001"}],
                "total_rows": 1, "execution_time_ms": 1,
            }}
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
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
            row = page.locator("#datasource-table tbody tr")
            row.evaluate("el => el.dataset.marker = 'keep'")
            row.click()
            assert row.get_attribute("data-marker") == "keep"
            assert row.evaluate("el => el.classList.contains('selected')")
            row.dblclick()
            page.wait_for_selector("#browser-dialog[open]")
            assert page.locator("#browser-dialog").evaluate("""el => {
              const rect = el.getBoundingClientRect();
              return {
                width: Math.abs(rect.width - innerWidth * 0.9) <= 1,
                height: Math.abs(rect.height - innerHeight * 0.9) <= 1,
                fullscreen: document.fullscreenElement === el,
                fallback: el.classList.contains('browser-fullscreen')
              };
            }""") == {"width": True, "height": True, "fullscreen": False, "fallback": False}
            page.wait_for_function(
                "document.querySelector('#table-list button.active')?.dataset.table === 'orders'"
            )
            assert page.locator('[data-tab="ddl"]').evaluate("el => el.classList.contains('active')")
            page.locator('[data-tab="schema"]').click()
            page.wait_for_function(
                "document.querySelector('#browser-result')?.textContent.includes('order_no')"
            )

            assert page.locator("#table-list button.active").get_attribute("data-table") == "orders"
            active_item = page.locator("#table-list button.active")
            assert active_item.locator("b").get_attribute("title") == "orders"
            assert active_item.locator(".muted").get_attribute("title") == long_comment
            assert active_item.locator(".muted").evaluate(
                "el => getComputedStyle(el).color"
            ) == "rgb(239, 246, 255)"
            for selector in ("b", ".muted"):
                styles = active_item.locator(selector).evaluate("""el => {
                  const s = getComputedStyle(el);
                  return {display: s.display, overflow: s.overflow, textOverflow: s.textOverflow, whiteSpace: s.whiteSpace};
                }""")
                assert styles == {
                    "display": "block",
                    "overflow": "hidden",
                    "textOverflow": "ellipsis",
                    "whiteSpace": "nowrap",
                }
            assert page.locator('[data-tab="schema"]').evaluate("el => el.classList.contains('active')")
            assert "字段名称" in page.locator("#browser-result").inner_text()
            assert "order_no" in page.locator("#browser-result").inner_text()
            assert preview_calls == []
            page.locator('[data-tab="preview"]').click()
            page.wait_for_function(
                "document.querySelector('#browser-result')?.textContent.includes('A001')"
            )
            assert page.locator("#browser-result th").all_inner_texts() == ["id", "order_no"]
            for selector in ("#browser-result th", "#browser-result td"):
                borders = page.locator(selector).evaluate_all("""els => els.map(el => {
                  const s = getComputedStyle(el);
                  return {width: s.borderRightWidth, style: s.borderRightStyle};
                })""")
                assert borders[0] == {"width": "1px", "style": "solid"}
                assert borders[-1] == {"width": "0px", "style": "none"}
            page.locator("#browser-dialog .dialog-header button").click()
            page.wait_for_function("document.querySelector('#browser-dialog').open === false")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_desktop_double_click_keeps_maximized_window_and_90_percent_dialog():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": [{
                "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
                "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        elif path.endswith("/api/browse/tables"):
            payload = {"ok": True, "data": [{"table_name": "orders", "table_comment": "订单表"}]}
        elif path.endswith("/api/browse/schema"):
            payload = {"ok": True, "data": {"columns": [{"field": "id", "comment": "主键", "type": "bigint"}]}}
        elif path.endswith("/api/browse/ddl"):
            payload = {"ok": True, "data": {"ddl": "CREATE TABLE `orders` (\n  `id` bigint\n);", "dialect": "mysql", "source": "native"}}
        else:
            payload = {"ok": True, "data": []}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("**/api/**", mock_api)
            page.add_init_script("""
              window.__fullscreenCalls = [];
              window.pywebview = { api: {
                get_session_token: async () => 'test-token',
                enter_fullscreen: async () => { window.__fullscreenCalls.push('enter'); },
                exit_fullscreen: async () => { window.__fullscreenCalls.push('exit'); }
              } };
            """)
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html?desktop=1")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
            page.locator("#datasource-table tbody tr").dblclick()
            page.wait_for_selector("#browser-dialog[open]")
            page.wait_for_function("window.__fullscreenCalls.length === 0")
            assert page.locator("#browser-dialog").evaluate("""el => {
              const rect = el.getBoundingClientRect();
              return Math.abs(rect.width - innerWidth * 0.9) <= 1
                && Math.abs(rect.height - innerHeight * 0.9) <= 1
                && !el.classList.contains('browser-fullscreen');
            }""")
            page.locator("#browser-dialog .dialog-header button").click()
            page.wait_for_function("window.__fullscreenCalls.length === 0")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
