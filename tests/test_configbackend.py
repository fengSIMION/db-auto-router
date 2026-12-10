from pathlib import Path

from db_auto_router import configbackend, secrets_store


def _ds(code, dir_path="*", default=0):
    return {"dir": dir_path, "name": code, "code": code, "type": "mysql",
            "url": "127.0.0.1:3306", "user": "root", "pwd": "x",
            "schema": "", "default": default, "confirm": 1}


def test_fetch_all_groups_workspace_and_orders_by_created_time(tmp_path, monkeypatch):
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    for code, dir_path in (("a_old", "A"), ("b_mid", "B"), ("a_new", "A")):
        ok, message = backend.save_row(None, _ds(code, dir_path))
        assert ok, message

    import sqlite3
    conn = sqlite3.connect(str(tmp_path / "datasources.db"))
    conn.executemany(
        "UPDATE mcp_datasource_config SET created_at=? WHERE db_code=?",
        [("2026-01-01 00:00:00", "a_old"), ("2026-02-01 00:00:00", "b_mid"),
         ("2026-03-01 00:00:00", "a_new")])
    conn.commit()
    conn.close()

    order = [row[2] for row in backend.fetch_all()]
    # A 组含最新创建的 a_new → 整组在前；组内按创建时间新→旧；B 组在后
    assert order == ["a_new", "a_old", "b_mid"]


def test_new_row_records_created_time_and_update_keeps_it(tmp_path, monkeypatch):
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    ok, message = backend.save_row(None, _ds("demo_db"))
    assert ok, message

    import sqlite3
    db_path = str(tmp_path / "datasources.db")
    conn = sqlite3.connect(db_path)
    created = conn.execute("SELECT created_at FROM mcp_datasource_config").fetchone()[0]
    conn.close()
    assert created  # 新增即写入创建时间

    values = _ds("demo_db")
    values["name"] = "Renamed"
    ok, message = backend.save_row(("*", "demo_db"), values)
    assert ok, message
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT created_at, db_name FROM mcp_datasource_config").fetchone() == (
        created, "Renamed")
    conn.close()


def test_legacy_sqlite_db_gets_created_at_column_automatically(tmp_path, monkeypatch):
    db_path = tmp_path / "datasources.db"
    import sqlite3
    conn = sqlite3.connect(str(db_path))
    conn.execute("""CREATE TABLE mcp_datasource_config (
        dir_path TEXT NOT NULL DEFAULT '*', db_name TEXT, db_code TEXT NOT NULL,
        db_type TEXT NOT NULL, conn_url TEXT NOT NULL, db_user TEXT NOT NULL,
        db_password TEXT NOT NULL, db_schema TEXT, is_default INTEGER DEFAULT 0,
        write_confirm INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (dir_path, db_code))""")
    conn.execute(
        "INSERT INTO mcp_datasource_config (dir_path, db_name, db_code, db_type, conn_url,"
        " db_user, db_password, is_default, write_confirm) VALUES (?,?,?,?,?,?,?,?,?)",
        ("*", "Legacy", "legacy", "mysql", "127.0.0.1:3306", "root", "plain", 1, 1))
    conn.commit()
    conn.close()

    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(db_path))
    backend = configbackend.SqliteBackend()
    assert [row[2] for row in backend.fetch_all()] == ["legacy"]

    conn = sqlite3.connect(str(db_path))
    cols = {row[1] for row in conn.execute("PRAGMA table_info(mcp_datasource_config)")}
    conn.close()
    assert "created_at" in cols


def test_configbackend_has_no_tk_dependency():
    source = Path(configbackend.__file__).read_text(encoding="utf-8")
    assert "import tkinter" not in source
    assert "messagebox" not in source
    assert "ttk" not in source


def test_sqlite_backend_keeps_existing_row_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    ok, message = backend.save_row(None, {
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
    assert ok, message
    assert backend.fetch_all() == [
        ("*", "Demo", "demo_db", "mysql", "127.0.0.1:3306", "root", "", 1, 1)
    ]


def test_mysql_bump_version_returns_warning_instead_of_opening_dialog(monkeypatch):
    backend = configbackend.MysqlBackend()
    monkeypatch.setattr(
        "db_auto_router.datasources.bump_mysql_config_version",
        lambda: "version table unavailable",
    )
    assert backend.bump_version() == "version table unavailable"


def test_sqlite_password_is_encrypted_at_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    ok, message = backend.save_row(None, {
        "dir": "*", "name": "Demo", "code": "demo_db", "type": "mysql",
        "url": "127.0.0.1:3306", "user": "root", "pwd": "secret",
        "schema": "", "default": 1, "confirm": 1,
    })
    assert ok, message

    import sqlite3
    conn = sqlite3.connect(str(tmp_path / "datasources.db"))
    stored = conn.execute("SELECT db_password FROM mcp_datasource_config").fetchone()[0]
    conn.close()

    assert stored != "secret"
    assert stored.startswith("dpapi:") if secrets_store.is_dpapi_available() else stored == "secret"
    assert backend.fetch_pwd("*", "demo_db") == "secret"


def test_sqlite_legacy_plaintext_password_remains_readable(tmp_path, monkeypatch):
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    backend = configbackend.SqliteBackend()
    backend.initialize()
    import sqlite3
    conn = sqlite3.connect(str(tmp_path / "datasources.db"))
    conn.execute(
        "INSERT INTO mcp_datasource_config (dir_path, db_name, db_code, db_type, conn_url, db_user, db_password, is_default, write_confirm) VALUES (?,?,?,?,?,?,?,?,?)",
        ("*", "Legacy", "legacy", "mysql", "127.0.0.1:3306", "root", "plain-secret", 1, 1),
    )
    conn.commit()
    conn.close()

    assert backend.fetch_pwd("*", "legacy") == "plain-secret"
