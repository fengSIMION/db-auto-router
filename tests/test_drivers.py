# -*- coding: utf-8 -*-
"""Database driver loading regression tests."""
from db_auto_router import drivers


def test_mysql_driver_preloads_common_auth_plugins(monkeypatch):
    calls = []
    real_import = drivers.importlib.import_module

    def tracking_import(name):
        calls.append(name)
        return real_import(name)

    monkeypatch.setattr(drivers.importlib, "import_module", tracking_import)
    drivers._cache.clear()
    try:
        drivers.get_driver("mysql")
    finally:
        drivers._cache.clear()

    assert "mysql.connector" in calls
    assert "mysql.connector.plugins.mysql_native_password" in calls
    assert "mysql.connector.plugins.caching_sha2_password" in calls
    assert "mysql.connector.plugins.sha256_password" in calls
    assert "mysql.connector.plugins.mysql_clear_password" in calls


def test_connect_mysql_forces_pure_python(monkeypatch):
    captured = {}
    connection = object()

    def connect(**kwargs):
        captured.update(kwargs)
        return connection

    driver = type("Driver", (), {"connect": staticmethod(connect)})()
    monkeypatch.setattr(drivers, "get_driver", lambda db_type: driver)

    result = drivers.connect_mysql(host="127.0.0.1", use_pure=False)

    assert result is connection
    assert captured["use_pure"] is True


def test_runtime_mysql_paths_use_shared_connector():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    paths = [
        root / "db_auto_router" / "console.py",
        root / "db_auto_router" / "configbackend.py",
        root / "db_auto_router" / "datasources.py",
        root / "db_auto_router" / "directconn.py",
        root / "db_auto_router" / "webui" / "first_run.py",
        root / "tools" / "migrate_datasources.py",
    ]
    for path in paths:
        assert "mysql.connector.connect(" not in path.read_text(encoding="utf-8"), path
