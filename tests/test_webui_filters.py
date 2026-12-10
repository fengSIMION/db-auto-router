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


def _rows():
    return [
        {"dir": "D:/workspace/alpha", "name": "Alpha CRM", "code": "alpha_db", "type": "mysql", "url": "10.0.0.1:3306", "user": "root", "schema": "", "default": 1, "confirm": 1, "has_password": True},
        {"dir": "D:/workspace/alpha", "name": "Alpha Warehouse", "code": "warehouse_db", "type": "postgres", "url": "10.0.0.2:5432", "user": "analyst", "schema": "", "default": 0, "confirm": 0, "has_password": False},
        {"dir": "D:/workspace/beta", "name": "Beta ERP", "code": "beta_db", "type": "mysql", "url": "10.0.0.3:3306", "user": "erp_user", "schema": "", "default": 0, "confirm": 1, "has_password": True},
        {"dir": "D:/workspace/beta", "name": "Beta Audit", "code": "audit_db", "type": "dm", "url": "10.0.0.4:5236", "user": "audit_user", "schema": "", "default": 0, "confirm": 1, "has_password": False},
    ]


def test_datasource_filters_combine_and_clear():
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
            payload = {"ok": True, "data": _rows(), "meta": {"total_rows": len(_rows())}}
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
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 4")
            assert page.locator("#toolbar-actions button").all_inner_texts() == ["+ 添加", "编辑", "删除"]
            assert page.locator("#toolbar #filter-bar").count() == 1
            layout = page.evaluate("""() => {
              const actions = document.querySelector('#toolbar-actions').getBoundingClientRect();
              const filterBar = document.querySelector('#filter-bar');
              const filters = filterBar.getBoundingClientRect();
              const items = [...filterBar.children].map(el => el.getBoundingClientRect());
              const gaps = items.slice(1).map((rect, index) => rect.left - items[index].right);
              return {
                actionsRight: actions.right,
                filtersLeft: filters.left,
                filtersRight: filters.right,
                clearRight: document.querySelector('#clear-filters').getBoundingClientRect().right,
                minGap: Math.min(...gaps),
                maxGap: Math.max(...gaps),
                actionsCenter: actions.top + actions.height / 2,
                filtersCenter: filters.top + filters.height / 2,
                toolbarText: document.querySelector('#toolbar').innerText
              };
            }""")
            assert layout["filtersLeft"] >= layout["actionsRight"]
            assert abs(layout["actionsCenter"] - layout["filtersCenter"]) <= 2
            assert abs(layout["clearRight"] - layout["filtersRight"]) <= 1
            assert layout["maxGap"] - layout["minGap"] <= 1
            assert "复制" not in layout["toolbarText"]
            assert "测试连接" not in layout["toolbarText"]
            button_styles = page.locator("#toolbar-actions button").evaluate_all("""els => els.map(el => {
              const s = getComputedStyle(el);
              return {text: el.innerText, background: s.backgroundColor, color: s.color};
            })""")
            assert button_styles == [
                {"text": "+ 添加", "background": "rgb(37, 99, 235)", "color": "rgb(255, 255, 255)"},
                {"text": "编辑", "background": "rgb(239, 246, 255)", "color": "rgb(29, 78, 216)"},
                {"text": "删除", "background": "rgb(254, 242, 242)", "color": "rgb(185, 28, 28)"},
            ]
            clear_style = page.locator("#clear-filters").evaluate("""el => {
              const s = getComputedStyle(el);
              return {background: s.backgroundColor, color: s.color};
            }""")
            assert clear_style == {"background": "rgb(241, 245, 249)", "color": "rgb(71, 85, 105)"}

            assert page.locator("#filter-has-password").count() == 0
            assert "仅已保存密码" not in page.locator("#toolbar").inner_text()

            page.locator("#filter-workspace").select_option("D:/workspace/alpha")
            page.locator("#filter-keyword").fill("alpha")
            page.locator("#filter-type").select_option("mysql")
            assert page.locator("#datasource-table tbody tr").count() == 1
            assert "alpha_db" in page.locator("#datasource-table tbody").inner_text()

            page.locator("#filter-default").check()
            page.locator("#filter-confirm").check()
            assert page.locator("#datasource-table tbody tr").count() == 1

            page.locator("#filter-keyword").fill("warehouse")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 0")
            assert page.locator("#datasource-table tbody tr").count() == 0
            assert page.locator("#empty-state").is_visible()

            page.locator("#clear-filters").click()
            assert page.locator("#datasource-table tbody tr").count() == 4
            assert page.locator("#filter-workspace").input_value() == ""
            assert page.locator("#filter-keyword").input_value() == ""
            assert page.locator("#filter-type").input_value() == ""
            assert not page.locator("#filter-default").is_checked()
            assert not page.locator("#filter-confirm").is_checked()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_long_workspace_option_is_truncated_without_horizontal_scroll():
    server, thread = _serve_static()
    long_workspace = "D:/workspace/" + "very_long_project_directory/" * 12
    rows = [{
        "dir": long_workspace, "name": "Long workspace", "code": "long_db",
        "type": "mysql", "url": "10.0.0.1:3306", "user": "root", "schema": "",
        "default": 1, "confirm": 1, "has_password": True,
    }]

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": rows, "meta": {"total_rows": 1}}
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

            option = page.locator("#filter-workspace option").nth(1)
            option_text = option.inner_text()
            assert ".." in option_text
            assert option.get_attribute("value") == long_workspace
            assert option.get_attribute("title") == long_workspace

            metrics = page.locator("#toolbar").evaluate("""el => ({
              scrollWidth: el.scrollWidth,
              clientWidth: el.clientWidth,
              overflowX: getComputedStyle(el).overflowX
            })""")
            select_width = page.locator("#filter-workspace").evaluate("el => el.getBoundingClientRect().width")
            assert metrics["scrollWidth"] <= metrics["clientWidth"] + 1
            assert metrics["overflowX"] == "hidden"
            assert 180 <= select_width <= 260
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_single_workspace_select_shrinks_to_fit_content():
    server, thread = _serve_static()
    rows = [{
        "dir": "D:/a", "name": "Only one", "code": "one_db",
        "type": "mysql", "url": "10.0.0.1:3306", "user": "root", "schema": "",
        "default": 1, "confirm": 1, "has_password": True,
    }]

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True,
            }}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": rows, "meta": {"total_rows": 1}}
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

            select = page.locator("#filter-workspace")
            all_width = select.evaluate("el => el.getBoundingClientRect().width")
            select.select_option("D:/a")
            selected_width = select.evaluate("el => el.getBoundingClientRect().width")

            assert 180 <= all_width <= 260
            assert 180 <= selected_width <= 260
            keyword_width = page.locator("#filter-keyword").evaluate(
                "el => el.getBoundingClientRect().width"
            )
            assert keyword_width <= 240
            workspace_cell_width = page.locator("#datasource-table tbody tr td").nth(1).evaluate(
                "el => el.getBoundingClientRect().width"
            )
            assert workspace_cell_width <= 240
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
