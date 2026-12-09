from fastapi.testclient import TestClient

from db_auto_router.webui.server import build_app


def make_client(tmp_path, monkeypatch):
    from db_auto_router import configbackend

    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    app = build_app(backend=backend, token="test-token")
    return TestClient(app), {"X-Auth-Token": "test-token"}, backend


def test_health_and_datasources_endpoints(tmp_path, monkeypatch):
    client, headers, _backend = make_client(tmp_path, monkeypatch)

    assert client.get("/api/health", headers=headers).json()["ok"] is True
    response = client.get("/api/datasources", headers=headers)
    assert response.status_code == 200
    assert response.json()["data"] == []


def test_audit_endpoint_returns_entries_and_metadata(tmp_path, monkeypatch):
    import json
    from db_auto_router import audit

    client, headers, _backend = make_client(tmp_path, monkeypatch)
    audit_dir = tmp_path / "logs"
    audit_dir.mkdir()
    (audit_dir / "audit-20261206.jsonl").write_text(
        json.dumps({"ts": "2026-12-06 10:00:00", "tool": "query", "db_code": "demo", "project_name": "Alpha", "workspace_dir": "D:/alpha", "sql": "SELECT 1", "status": "ok"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "AUDIT_ENABLED", True)
    monkeypatch.setattr(audit, "AUDIT_LOG_DIR", str(audit_dir))
    monkeypatch.setattr(audit, "AUDIT_SCAN_DAYS", 30)

    response = client.get("/api/audit?limit=20&tool=query&db_code=demo&project_name=Alpha&workspace_dir=D%3A%2Falpha&days=30", headers=headers)

    body = response.json()
    assert body["ok"] is True
    assert body["data"]["entries"][0]["sql"] == "SELECT 1"
    assert body["data"]["entries"][0]["project_name"] == "Alpha"
    assert body["data"]["entries"][0]["workspace_dir"] == "D:/alpha"
    assert body["data"]["audit_dir"] == str(audit_dir.resolve())


def test_ui_theme_endpoint_persists_file(tmp_path, monkeypatch):
    client, headers, _backend = make_client(tmp_path, monkeypatch)
    from db_auto_router import runtime_paths

    monkeypatch.setattr(runtime_paths, "application_base_dir", lambda: tmp_path)
    body = client.post("/api/ui/theme", headers=headers, json={"dark": True}).json()
    assert body["ok"] is True
    assert (tmp_path / "ui-theme.json").read_text(encoding="utf-8") == '{"dark": true}'
    body = client.post("/api/ui/theme", headers=headers, json={"dark": False}).json()
    assert body["ok"] is True
    assert (tmp_path / "ui-theme.json").read_text(encoding="utf-8") == '{"dark": false}'


def test_workspace_open_endpoint_opens_existing_dir(tmp_path, monkeypatch):
    from db_auto_router.webui import service

    client, headers, _backend = make_client(tmp_path, monkeypatch)
    calls = []

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            calls.append(cmd)

    monkeypatch.setattr(service.subprocess, "Popen", FakePopen)
    target = tmp_path / "ws"
    target.mkdir()

    body = client.post("/api/workspace/open", headers=headers, json={"dir": str(target)}).json()
    assert body["ok"] is True
    assert calls and calls[0][0] in ("explorer.exe", "open", "xdg-open")
    assert calls[0][1] == str(target.resolve())

    missing = client.post("/api/workspace/open", headers=headers, json={"dir": str(tmp_path / "missing")}).json()
    assert missing["ok"] is False
    star = client.post("/api/workspace/open", headers=headers, json={"dir": "*"}).json()
    assert star["ok"] is False


def test_create_datasource_never_returns_password(tmp_path, monkeypatch):
    client, headers, _backend = make_client(tmp_path, monkeypatch)

    response = client.post("/api/datasources", headers=headers, json={
        "dir": "*",
        "name": "Demo",
        "code": "demo_db",
        "type": "mysql",
        "url": "127.0.0.1:3306",
        "user": "root",
        "pwd": "secret",
        "schema": "",
        "default": 1,
        "confirm": 1,
    })
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert "secret" not in response.text

    listed = client.get("/api/datasources", headers=headers).json()["data"]
    assert listed[0]["has_password"] is True
    assert "pwd" not in listed[0]
    assert "db_password" not in listed[0]


def test_update_with_empty_password_preserves_existing_password(tmp_path, monkeypatch):
    client, headers, backend = make_client(tmp_path, monkeypatch)
    client.post("/api/datasources", headers=headers, json={
        "dir": "*",
        "name": "Demo",
        "code": "demo_db",
        "type": "mysql",
        "url": "127.0.0.1:3306",
        "user": "root",
        "pwd": "secret",
        "schema": "",
        "default": 1,
        "confirm": 1,
    })

    response = client.post("/api/datasources/update", headers=headers, json={
        "orig_dir": "*",
        "orig_code": "demo_db",
        "dir": "*",
        "name": "Demo 2",
        "code": "demo_db",
        "type": "mysql",
        "url": "127.0.0.1:3307",
        "user": "root",
        "pwd": "",
        "schema": "",
        "default": 1,
        "confirm": 1,
    })
    assert response.json()["ok"] is True
    assert backend.fetch_pwd("*", "demo_db") == "secret"


def test_delete_datasource(tmp_path, monkeypatch):
    client, headers, backend = make_client(tmp_path, monkeypatch)
    backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })

    response = client.post(
        "/api/datasources/delete",
        headers=headers,
        json={"dir": "*", "code": "demo_db"},
    )
    assert response.json()["ok"] is True
    assert backend.fetch_all() == []


def test_test_connection_reports_missing_driver(tmp_path, monkeypatch):
    client, headers, _backend = make_client(tmp_path, monkeypatch)

    def missing_driver(*_args):
        from db_auto_router.console import MissingDriverError
        raise MissingDriverError("mysql", "mysql-connector-python")

    monkeypatch.setattr("db_auto_router.console.probe_connection", missing_driver)
    response = client.post("/api/datasources/test", headers=headers, json={
        "type": "mysql",
        "url": "127.0.0.1:3306",
        "user": "root",
        "pwd": "secret",
        "code": "demo_db",
    })
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "MISSING_DRIVER"
    assert body["meta"]["package"] == "mysql-connector-python"


def test_driver_install_rejects_unknown_package(tmp_path, monkeypatch):
    client, headers, _backend = make_client(tmp_path, monkeypatch)
    response = client.post(
        "/api/drivers/install",
        headers=headers,
        json={"package": "requests"},
    )
    assert response.json()["error"]["code"] == "DRIVER_NOT_ALLOWED"


def test_test_connection_records_health_for_saved_datasource(tmp_path, monkeypatch):
    from db_auto_router import console, health_store

    client, headers, backend = make_client(tmp_path, monkeypatch)
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })
    monkeypatch.setattr(console, "probe_connection", lambda *args, **kwargs: {
        "connected": True,
        "message": "连接成功",
        "latency_ms": 15,
        "server_version": "MySQL 8.0",
    })

    response = client.post("/api/datasources/test", headers=headers, json={
        "type": "mysql",
        "url": "127.0.0.1:3306",
        "user": "root",
        "pwd": "",
        "code": "demo_db",
        "ref_dir": "*",
        "ref_code": "demo_db",
    })

    body = response.json()
    assert body["ok"] is True
    assert body["meta"]["latency_ms"] == 15
    assert body["meta"]["server_version"] == "MySQL 8.0"
    health = health_store.get_health("*", "demo_db")
    assert health["status"] == "up"
    assert health["latency_ms"] == 15


def test_list_datasources_includes_health_and_pool(tmp_path, monkeypatch):
    from db_auto_router import health_store

    client, headers, backend = make_client(tmp_path, monkeypatch)
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })
    health_store.record_health("*", "demo_db", {"status": "up", "latency_ms": 9})

    row = client.get("/api/datasources", headers=headers).json()["data"][0]

    assert row["health"]["status"] == "up"
    assert row["health"]["latency_ms"] == 9
    assert row["pool"]["total"] >= 0


def test_test_all_connections(tmp_path, monkeypatch):
    from db_auto_router import console, health_store

    client, headers, backend = make_client(tmp_path, monkeypatch)
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })
    monkeypatch.setattr(console, "probe_connection", lambda *args, **kwargs: {
        "connected": True,
        "message": "连接成功",
        "latency_ms": 7,
        "server_version": "MySQL 8.0",
    })

    response = client.post("/api/datasources/test-all", headers=headers)

    body = response.json()
    assert body["ok"] is True
    assert body["data"][0]["code"] == "demo_db"
    assert body["data"][0]["connected"] is True
    assert health_store.get_health("*", "demo_db")["status"] == "up"


def test_browse_query_rejects_write_sql(tmp_path, monkeypatch):
    client, headers, backend = make_client(tmp_path, monkeypatch)
    backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })
    response = client.post("/api/browse/query", headers=headers, json={
        "dir": "*",
        "code": "demo_db",
        "sql": "DELETE FROM orders",
    })
    assert response.json()["ok"] is False
    assert response.json()["error"]["code"] == "QUERY_FAILED"


def test_list_datasources_returns_structured_error_when_backend_fails():
    from db_auto_router.webui.server import build_app

    class FailingBackend:
        def fetch_all(self):
            raise RuntimeError("connection refused")

    app = build_app(backend=FailingBackend(), token="test-token")
    client = TestClient(app)
    response = client.get(
        "/api/datasources",
        headers={"X-Auth-Token": "test-token"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "CONFIG_BACKEND_ERROR"
    assert "connection refused" in body["error"]["message"]
