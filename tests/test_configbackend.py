from pathlib import Path

from db_auto_router import configbackend, secrets_store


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
