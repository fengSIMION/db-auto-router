from db_auto_router import console


def test_probe_mysql_uses_shared_pure_python_connector(monkeypatch):
    captured = {}

    class Conn:
        def close(self):
            captured["closed"] = True

    def connect(**kwargs):
        captured.update(kwargs)
        return Conn()

    monkeypatch.setattr("db_auto_router.drivers.connect_mysql", connect)
    monkeypatch.setattr(console, "_read_server_version", lambda conn, db_type: "8.0")

    result = console.probe_connection(
        "mysql", "127.0.0.1:3306", "root", "secret", "demo"
    )

    assert result["connected"] is True
    assert result["server_version"] == "8.0"
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 3306
    assert captured["database"] == "demo"
    assert captured["closed"] is True


def test_read_only_query_runs_both_guards(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "db_auto_router.sqlguard.validate_read_only_sql",
        lambda sql: calls.append(("regex", sql)),
    )
    monkeypatch.setattr(
        "db_auto_router.astguard.validate_read_statement_ast",
        lambda sql, dialect: calls.append(("ast", sql, dialect)),
    )
    monkeypatch.setattr(
        "db_auto_router.readengine.execute_read_only_query",
        lambda *args, **kwargs: {"data": [], "total_rows": 0},
    )
    result = console.execute_browser_read_only(
        "SELECT 1", {"db_type": "mysql"}, "demo", max_rows=100, summarize=False
    )
    assert result["total_rows"] == 0
    assert calls == [("regex", "SELECT 1"), ("ast", "SELECT 1", "mysql")]


def test_driver_install_rejects_unknown_package():
    try:
        console.install_driver("requests")
    except ValueError:
        pass
    else:
        raise AssertionError("未知包不应被允许安装")


def test_row_to_datasource_maps_all_fields():
    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "user", "demo_schema", 1, 0)
    assert console.row_to_datasource(row, "secret") == {
        "db_code": "demo_db",
        "db_type": "mysql",
        "conn_url": "127.0.0.1:3306",
        "db_user": "user",
        "db_password": "secret",
        "db_schema": "demo_schema",
        "is_default": 1,
        "write_confirm": 0,
    }
