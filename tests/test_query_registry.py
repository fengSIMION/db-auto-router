# -*- coding: utf-8 -*-
"""Active query registry and cancellation tests."""
from db_auto_router import query_registry


class _Cursor:
    def __init__(self, row):
        self.row = row
        self.closed = False
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True


class _Conn:
    def __init__(self, row):
        self._cursor = _Cursor(row)
        self.closed = False

    def cursor(self):
        return self._cursor

    def close(self):
        self.closed = True


def test_register_list_and_unregister_mysql_query():
    conn = _Conn((123,))
    query_registry.register_query(
        "q1",
        {"db_type": "mysql", "conn_url": "127.0.0.1:3306", "db_code": "demo", "db_user": "root", "db_password": "x"},
        "demo",
        "SELECT 1",
        conn,
        "mysql",
    )
    items = query_registry.list_active_queries()
    assert any(item["query_id"] == "q1" and item["server_pid"] == 123 for item in items)
    query_registry.unregister_query("q1")
    assert all(item["query_id"] != "q1" for item in query_registry.list_active_queries())


def test_cancel_mysql_query_uses_separate_connection(monkeypatch):
    conn = _Conn((123,))
    ds = {"db_type": "mysql", "conn_url": "127.0.0.1:3306", "db_code": "demo", "db_user": "root", "db_password": "x"}
    query_registry.register_query("q1", ds, "demo", "SELECT 1", conn, "mysql")
    admin = _Conn((None,))
    monkeypatch.setattr(query_registry, "_build_connection", lambda ds: admin)

    result = query_registry.cancel_query("q1")

    assert result["cancelled"] is True
    assert admin._cursor.executed[0][0] == "KILL QUERY 123"
    assert admin.closed is True
    query_registry.unregister_query("q1")


def test_cancel_postgres_query_uses_pg_cancel_backend(monkeypatch):
    conn = _Conn((456,))
    ds = {"db_type": "postgres", "conn_url": "host=127.0.0.1 dbname=demo", "db_code": "demo", "db_user": "u", "db_password": "x"}
    query_registry.register_query("q2", ds, "demo", "SELECT 1", conn, "postgres")
    admin = _Conn((True,))
    monkeypatch.setattr(query_registry, "_build_connection", lambda ds: admin)

    result = query_registry.cancel_query("q2")

    assert result["cancelled"] is True
    assert admin._cursor.executed[0][0] == "SELECT pg_cancel_backend(%s)"
    assert admin._cursor.executed[0][1] == (456,)
    query_registry.unregister_query("q2")


def test_cancel_missing_query_returns_false():
    assert query_registry.cancel_query("missing")["cancelled"] is False
