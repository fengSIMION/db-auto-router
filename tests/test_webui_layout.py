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


def test_datasource_table_fits_fullscreen_with_long_address():
    server, thread = _serve_static()
    long_url = "postgresql://very-long-host-name.example.com:5432/" + "very_long_database_name_" * 8
    long_workspace = "D:/workspace/projects/backend/inventory_service/" + "nested_module/" * 12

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
                "dir": long_workspace,
                "name": "示例库存服务", "code": "inventory_db", "type": "postgres",
                "url": long_url, "user": "inventory_user", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")

            metrics = page.locator(".table-scroll").evaluate("""el => ({
              scrollWidth: el.scrollWidth,
              clientWidth: el.clientWidth,
            })""")
            assert metrics["scrollWidth"] <= metrics["clientWidth"] + 1

            table_width = page.locator("#datasource-table").evaluate("el => el.getBoundingClientRect().width")
            assert table_width >= metrics["clientWidth"] - 1
            assert page.locator("#datasource-table").evaluate(
                "el => getComputedStyle(el).tableLayout"
            ) == "fixed"
            workspace_cell = page.locator("#datasource-table tbody tr td").nth(1)
            code_cell = page.locator("#datasource-table tbody tr td").nth(3)
            type_cell = page.locator("#datasource-table tbody tr td").nth(4)
            address_cell = page.locator("#datasource-table tbody tr td").nth(5)
            default_cell = page.locator("#datasource-table tbody tr td").nth(7)
            confirm_cell = page.locator("#datasource-table tbody tr td").nth(8)
            workspace_width = workspace_cell.evaluate("el => el.getBoundingClientRect().width")
            code_width = code_cell.evaluate("el => el.getBoundingClientRect().width")
            type_width = type_cell.evaluate("el => el.getBoundingClientRect().width")
            address_width = address_cell.evaluate("el => el.getBoundingClientRect().width")
            default_width = default_cell.evaluate("el => el.getBoundingClientRect().width")
            confirm_width = confirm_cell.evaluate("el => el.getBoundingClientRect().width")
            assert workspace_width > address_width
            assert workspace_width > address_width * 2
            workspace_text = workspace_cell.locator(".workspace-text").inner_text()
            assert workspace_text.startswith("D:/workspace/projects/backend/")
            assert workspace_text.endswith("nested_module/")
            assert "..." in workspace_text
            assert not workspace_text.endswith("...")
            assert workspace_cell.locator(".workspace-text").evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"
            )
            assert address_width == 180
            assert code_width <= 180
            assert type_width < 120
            assert default_width == 88
            assert confirm_width == 88
            assert confirm_cell.evaluate(
                "el => Math.abs(el.getBoundingClientRect().right - document.querySelector('#datasource-table').getBoundingClientRect().right) <= 1"
            )
            assert type_cell.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            assert workspace_cell.get_attribute("title") == long_workspace
            assert code_cell.get_attribute("title") == "inventory_db"
            assert address_cell.get_attribute("title") == long_url
            workspace_styles = workspace_cell.locator(".workspace-text").evaluate("""el => {
              const s = getComputedStyle(el);
              return {whiteSpace: s.whiteSpace, overflow: s.overflow, textOverflow: s.textOverflow};
            }""")
            assert workspace_styles == {
                "whiteSpace": "nowrap",
                "overflow": "hidden",
                "textOverflow": "ellipsis",
            }
            assert page.locator("#datasource-table .cell-text").evaluate_all(
                "els => els.every(el => getComputedStyle(el).whiteSpace === 'nowrap')"
            )
            styles = address_cell.locator(".address-text").evaluate("""el => {
              const s = getComputedStyle(el);
              return {overflow: s.overflow, textOverflow: s.textOverflow, whiteSpace: s.whiteSpace};
            }""")
            assert styles == {"overflow": "hidden", "textOverflow": "ellipsis", "whiteSpace": "nowrap"}
            for selector in ("#datasource-table th", "#datasource-table tbody td"):
                borders = page.locator(selector).evaluate_all("""els => els.slice(0, -1).map(el => {
                  const s = getComputedStyle(el);
                  return {width: s.borderRightWidth, style: s.borderRightStyle};
                })""")
                assert borders
                assert all(item == {"width": "1px", "style": "solid"} for item in borders)
                assert page.locator(selector).last.evaluate(
                    "el => getComputedStyle(el).borderRightWidth"
                ) == "0px"

            page.set_viewport_size({"width": 1280, "height": 800})
            page.wait_for_timeout(200)
            resized_metrics = page.locator(".table-scroll").evaluate("""el => ({
              scrollWidth: el.scrollWidth,
              clientWidth: el.clientWidth,
            })""")
            resized_table_width = page.locator("#datasource-table").evaluate(
                "el => el.getBoundingClientRect().width"
            )
            resized_address_width = address_cell.evaluate("el => el.getBoundingClientRect().width")
            assert resized_metrics["scrollWidth"] <= resized_metrics["clientWidth"] + 1
            assert resized_table_width >= resized_metrics["clientWidth"] - 1
            assert resized_address_width == 180
            resized_workspace_text = workspace_cell.locator(".workspace-text").inner_text()
            assert resized_workspace_text.startswith("D:/workspace/projects/backend")
            assert resized_workspace_text.endswith("nested_module/")
            assert "..." in resized_workspace_text
            assert confirm_cell.evaluate(
                "el => Math.abs(el.getBoundingClientRect().right - document.querySelector('#datasource-table').getBoundingClientRect().right) <= 1"
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_short_address_column_shrinks_to_content():
    server, thread = _serve_static()
    short_url = "127.0.0.1:3306"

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
                "dir": "D:/workspace/demo", "name": "Demo", "code": "demo_db",
                "type": "mysql", "url": short_url, "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")

            address_cell = page.locator("#datasource-table tbody tr td").nth(5)
            address_width = address_cell.evaluate("el => el.getBoundingClientRect().width")
            text_width = address_cell.locator(".address-text").evaluate("el => el.getBoundingClientRect().width")
            assert address_width < 180
            assert text_width < address_width
            assert address_cell.get_attribute("title") == short_url
            assert page.locator(".table-scroll").evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
