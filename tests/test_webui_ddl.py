import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from db_auto_router import introspection
from db_auto_router.webui.server import build_app

STATIC_DIR = Path(__file__).resolve().parents[1] / "db_auto_router" / "webui" / "static"
DDL = "CREATE TABLE `orders` (\n  `id` bigint NOT NULL AUTO_INCREMENT,\n  PRIMARY KEY (`id`)\n);"


def test_browse_preview_returns_readable_error_on_decode_failure(tmp_path, monkeypatch):
    from db_auto_router import configbackend
    from db_auto_router import console as console_mod

    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    client = TestClient(build_app(backend=backend, token="t"))
    headers = {"X-Auth-Token": "t"}
    client.post("/api/datasources", headers=headers, json={
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "dm",
        "url": "127.0.0.1:5236", "user": "SYSDBA", "pwd": "x", "schema": "",
        "default": 1, "confirm": 1,
    })

    def boom(*args, **kwargs):
        raise UnicodeDecodeError("gbk", b"\x81", 0, 1, "illegal multibyte sequence")

    monkeypatch.setattr(console_mod, "execute_browser_read_only", boom)
    response = client.post("/api/browse/preview", headers=headers,
                           json={"dir": "*", "code": "demo_db", "table": "t"})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "PREVIEW_DECODE_ERROR"
    assert "无法解码" in body["error"]["message"]


def test_synthesize_ddl_postgres_uses_quotes_and_comment_on():
    columns = [
        {"field": "id", "type": "bigint", "nullable": "NO", "comment": "主键"},
        {"field": "name", "type": "varchar(64)", "nullable": "YES", "comment": "名称"},
    ]
    indexes = [{"column_name": "id", "is_primary": 1, "seq_in_index": 1}]
    ddl = introspection._synthesize_ddl("orders", columns, indexes, "postgres")
    assert 'CREATE TABLE "orders"' in ddl
    assert '"id" bigint NOT NULL' in ddl
    assert 'PRIMARY KEY ("id")' in ddl
    assert 'COMMENT ON COLUMN "orders"."id" IS \'主键\';' in ddl


def test_get_table_ddl_dm_prefers_dbms_metadata(monkeypatch):
    import contextlib

    from db_auto_router import introspection

    class FakeCursor:
        def execute(self, sql, params=None):
            self.sql = sql

        def fetchone(self):
            return ('CREATE TABLE "SCM"."k_area" (...)',)

    class FakeConn:
        def cursor(self):
            return FakeCursor()

    @contextlib.contextmanager
    def fake_safe_cursor(conn):
        yield FakeCursor()

    monkeypatch.setattr(introspection, "get_connection", lambda ds, db: FakeConn())
    monkeypatch.setattr(introspection, "put_connection", lambda ds, conn, db: None)
    monkeypatch.setattr(introspection, "safe_cursor", fake_safe_cursor)
    monkeypatch.setattr(
        introspection, "get_table_schema",
        lambda t, ds, db: {"columns": [], "indexes": [], "constraints": []},
    )
    info = introspection.get_table_ddl("k_area", {"db_type": "dm", "db_user": "scm"}, "scm")
    assert info["source"] == "native"
    assert info["ddl"].startswith("CREATE TABLE")


def test_table_search_filters_dollar_internal_tables():
    src = (Path(__file__).resolve().parents[1] / "db_auto_router" / "introspection.py").read_text(encoding="utf-8")
    assert src.count("NOT LIKE '%$%'") >= 4


def test_synthesize_ddl_mysql_uses_backticks_and_inline_comment():
    columns = [
        {"field": "id", "type": "bigint", "nullable": "NO", "extra": "auto_increment", "comment": "主键"},
    ]
    indexes = [{"column_name": "id", "is_primary": 1, "seq_in_index": 1}]
    ddl = introspection._synthesize_ddl("orders", columns, indexes, "mysql")
    assert "CREATE TABLE `orders`" in ddl
    assert "`id` bigint NOT NULL AUTO_INCREMENT" in ddl
    assert "COMMENT '主键'" in ddl
    assert "PRIMARY KEY (`id`)" in ddl


def test_browse_ddl_endpoint_returns_ddl(tmp_path, monkeypatch):
    from db_auto_router import configbackend

    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    client = TestClient(build_app(backend=backend, token="t"))
    headers = {"X-Auth-Token": "t"}
    client.post("/api/datasources", headers=headers, json={
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "x", "schema": "",
        "default": 1, "confirm": 1,
    })
    monkeypatch.setattr(introspection, "get_table_ddl", lambda table, ds, default_db: {
        "ddl": DDL, "dialect": "mysql", "source": "native",
    })
    body = client.post("/api/browse/ddl", headers=headers, json={
        "dir": "*", "code": "demo_db", "table": "orders",
    }).json()
    assert body["ok"] is True
    assert body["data"]["ddl"] == DDL
    missing = client.post("/api/browse/ddl", headers=headers, json={"dir": "*", "code": "demo_db"}).json()
    assert missing["ok"] is False


def _serve_static():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(STATIC_DIR.parent))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_ddl_tab_is_first_and_copy_writes_clipboard():
    server, thread = _serve_static()

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {"kind": "sqlite", "desc": "d", "desc_short": "d", "fingerprint": 1, "fingerprint_text": "d", "can_refresh": False, "has_write_confirm": True}}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": [{"dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql", "url": "127.0.0.1:3306", "user": "root", "schema": "", "default": 1, "confirm": 1, "has_password": True}], "meta": {"total_rows": 1}}
        elif path.endswith("/api/browse/tables"):
            payload = {"ok": True, "data": [{"table_name": "orders", "table_comment": "订单表"}]}
        elif path.endswith("/api/browse/ddl"):
            payload = {"ok": True, "data": {"ddl": DDL, "dialect": "mysql", "source": "native"}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            context.grant_permissions(["clipboard-read", "clipboard-write"])
            page = context.new_page()
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 1")
            page.locator("#datasource-table tbody tr").dblclick()
            page.wait_for_selector("#browser-dialog[open]")
            page.wait_for_function("document.querySelector('#table-list button.active')?.dataset.table === 'orders'")
            tabs = page.locator("#browser-dialog [data-tab]").evaluate_all("els => els.map(e => e.dataset.tab)")
            assert tabs[0] == "ddl"
            assert page.locator('[data-tab="ddl"]').evaluate("el => el.classList.contains('active')")
            page.wait_for_function("document.querySelector('.ddl-pre')?.textContent.includes('CREATE TABLE')")
            assert "orders" in page.locator("#browser-result .ddl-toolbar").inner_text()
            page.locator("#ddl-copy").click()
            page.wait_for_timeout(200)
            assert page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n") == DDL
            assert "已复制" in page.locator("#browser-dialog .toast").inner_text()
            assert page.locator("#toast-root .toast").count() == 0
            context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_browse_preview_diagnoses_undecodable_column(tmp_path, monkeypatch):
    from db_auto_router import configbackend
    from db_auto_router import console as console_mod
    from db_auto_router import introspection

    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    client = TestClient(build_app(backend=backend, token="t"))
    headers = {"X-Auth-Token": "t"}
    client.post("/api/datasources", headers=headers, json={
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "dm",
        "url": "127.0.0.1:5236", "user": "SYSDBA", "pwd": "x", "schema": "",
        "default": 1, "confirm": 1,
    })
    monkeypatch.setattr(introspection, "get_table_schema", lambda t, ds, db: {
        "columns": [
            {"field": "id", "type": "BIGINT"},
            {"field": "area_range", "type": "TEXT"},
        ],
        "indexes": [], "constraints": [],
    })

    def fake_execute(sql, ds, code, max_rows=100, summarize=False):
        if "area_range" in sql or sql.startswith("SELECT * FROM (SELECT * FROM"):
            raise UnicodeDecodeError("gbk", b"\x81", 0, 1, "illegal multibyte sequence")
        return {"columns": [], "data": []}

    monkeypatch.setattr(console_mod, "execute_browser_read_only", fake_execute)
    body = client.post("/api/browse/preview", headers=headers,
                       json={"dir": "*", "code": "demo_db", "table": "t"}).json()
    assert body["ok"] is False
    assert body["error"]["code"] == "PREVIEW_DECODE_ERROR"
    message = body["error"]["message"]
    assert "area_range（TEXT）" in message
    assert "0x81" in message
    assert "其余 1 个字段可正常读取" in message


def test_error_toast_is_sticky_until_closed():
    server, thread = _serve_static()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_context().new_page()
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("typeof toast === 'function'")
            page.evaluate("document.querySelectorAll('#toast-root .toast').forEach(n => n.remove())")
            page.evaluate("toast('数据预览失败详情', 'error')")
            assert page.locator("#toast-root .toast.error .toast-close").count() == 1
            page.wait_for_timeout(3600)
            assert page.locator("#toast-root .toast.error").count() == 1
            page.locator("#toast-root .toast.error .toast-close").click()
            assert page.locator("#toast-root .toast.error").count() == 0
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
