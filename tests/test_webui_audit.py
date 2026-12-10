import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

STATIC_DIR = Path(__file__).resolve().parents[1] / "db_auto_router" / "webui" / "static"


def test_audit_log_button_opens_filterable_dialog():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(STATIC_DIR.parent))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    audit_requests = []
    long_sql = "SELECT * FROM orders WHERE " + "order_no = 'A0001' OR " * 20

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
                "dir": "D:/workspace/alpha", "name": "Alpha CRM", "code": "alpha_db",
                "type": "mysql", "url": "127.0.0.1:3306", "user": "root", "schema": "",
                "default": 1, "confirm": 1, "has_password": True,
            }], "meta": {"total_rows": 1}}
        elif "/api/audit" in path:
            audit_requests.append(path)
            payload = {"ok": True, "data": {
                "entries": [{
                    "ts": "2026-12-06 10:00:00", "tool": "query", "db_code": "demo",
                    "project_name": "Alpha CRM", "workspace_dir": "D:/workspace/alpha",
                    "sql": long_sql, "status": "ok", "detail": "",
                    "execution_time_ms": 12, "rows": 3,
                }],
                "total_scanned": 1, "files_scanned": 1, "scan_days": 30,
                "audit_dir": "D:/DataPilot/logs",
            }}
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
            page.wait_for_function("document.querySelector('#open-audit') !== null")
            audit_button_style = page.locator("#open-audit").evaluate("""el => {
              const s = getComputedStyle(el);
              return {background: s.backgroundColor, color: s.color, border: s.borderColor};
            }""")
            assert audit_button_style == {
                "background": "rgb(239, 246, 255)",
                "color": "rgb(29, 78, 216)",
                "border": "rgb(191, 219, 254)",
            }

            page.locator("#open-audit").click()
            page.wait_for_selector("#audit-dialog[open]")
            page.wait_for_function("document.querySelector('#audit-table tbody tr') !== null")

            headers = page.locator("#audit-table thead th").all_inner_texts()
            assert headers == ["时间", "项目", "工具", "数据源", "状态", "耗时(ms)", "SQL / 详情"]
            assert "Alpha CRM" in page.locator("#audit-table").inner_text()
            assert "D:/DataPilot/logs" not in page.locator("#audit-status").inner_text()
            preview = page.locator(".audit-sql-preview")
            full = page.locator(".audit-sql-full")
            toggle = page.locator(".audit-sql-toggle")
            assert preview.inner_text().endswith("...")
            assert len(preview.inner_text()) < len(long_sql)
            assert full.is_hidden()
            toggle.click()
            assert full.is_visible()
            assert long_sql in full.inner_text()
            toggle.click()
            assert full.is_hidden()
            assert "扫描 1 个文件" in page.locator("#audit-status").inner_text()
            assert page.locator("#audit-db-code").evaluate("el => el.tagName") == "SELECT"
            assert page.locator("#audit-project").evaluate("el => el.tagName") == "SELECT"
            assert page.locator("#audit-workspace").evaluate("el => el.tagName") == "SELECT"
            assert page.locator("#audit-tool").evaluate("el => el.tagName") == "SELECT"
            assert page.locator("#audit-dialog [data-close]").count() == 1
            assert page.locator("#audit-db-code option").all_inner_texts() == ["全部数据源", "alpha_db"]
            page.locator("#audit-tool").select_option("execute")
            page.locator("#audit-db-code").select_option("alpha_db")
            page.wait_for_timeout(300)
            assert any(
                "tool=execute" in path and "db_code=alpha_db" in path
                and "project_name=" not in path and "workspace_dir=" not in path
                for path in audit_requests
            )
            page.locator("#audit-project").select_option("Alpha CRM")
            page.locator("#audit-workspace").select_option("D:/workspace/alpha")
            page.wait_for_timeout(300)
            assert any(
                "project_name=Alpha+CRM" in path and "workspace_dir=D%3A%2Fworkspace%2Falpha" in path
                and "db_code=alpha_db" in path
                for path in audit_requests
            )
            page.locator("#audit-reset").click()
            page.wait_for_timeout(300)
            assert page.locator("#audit-project").input_value() == ""
            assert page.locator("#audit-workspace").input_value() == ""
            assert page.locator("#audit-db-code").input_value() == ""
            assert page.locator("#audit-tool").input_value() == ""
            assert page.locator("#audit-days").input_value() == "30"
            assert page.locator("#audit-limit").input_value() == "100"
            last = audit_requests[-1]
            assert "project_name=" not in last and "workspace_dir=" not in last
            assert "db_code=" not in last and "tool=" not in last
            small = page.locator("#audit-dialog").evaluate(
                "el => { const r = el.getBoundingClientRect(); return {w: r.width, h: r.height}; }"
            )
            page.set_viewport_size({"width": 2560, "height": 1440})
            page.wait_for_timeout(200)
            large = page.locator("#audit-dialog").evaluate(
                "el => { const r = el.getBoundingClientRect(); return {w: r.width, h: r.height}; }"
            )
            assert large["w"] > small["w"] + 500
            assert large["h"] > small["h"] + 300
            assert large["w"] <= 2560 and large["h"] <= 1440
            page.locator("#audit-dialog .dialog-header button").click()
            page.wait_for_function("document.querySelector('#audit-dialog').open === false")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
