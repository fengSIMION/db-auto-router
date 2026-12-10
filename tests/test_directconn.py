# -*- coding: utf-8 -*-
"""Direct connection factory regression tests."""
from db_auto_router import directconn


def test_mysql_connection_uses_shared_pure_python_connector(monkeypatch):
    captured = {}
    connection = object()

    def connect(**kwargs):
        captured.update(kwargs)
        return connection

    monkeypatch.setattr(directconn, "connect_mysql", connect)

    ds = {
        "db_type": "mysql",
        "conn_url": "127.0.0.1:3306",
        "db_code": "demo",
        "db_user": "root",
        "db_password": "secret",
    }

    result = directconn._build_connection(ds)

    assert result is connection
    assert "use_pure" not in captured
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 3306
    assert captured["database"] == "demo"
