# -*- coding: utf-8 -*-
"""Track active read-only queries and cancel them server-side where supported."""
from __future__ import annotations

import threading
from datetime import datetime

from db_auto_router.directconn import _build_connection

_ACTIVE = {}
_LOCK = threading.RLock()


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _server_identity(conn, dialect: str):
    cur = conn.cursor()
    try:
        if dialect == "mysql":
            cur.execute("SELECT CONNECTION_ID()")
            row = cur.fetchone()
            return {"server_pid": int(row[0])} if row and row[0] else {}
        if dialect in ("postgres", "gaussdb"):
            cur.execute("SELECT pg_backend_pid()")
            row = cur.fetchone()
            return {"server_pid": int(row[0])} if row and row[0] else {}
        if dialect == "oracle":
            cur.execute("SELECT SID, SERIAL# FROM v$session WHERE AUDSID = USERENV('SESSIONID')")
            row = cur.fetchone()
            return {"sid": int(row[0]), "serial": int(row[1])} if row else {}
        return {}
    except Exception:
        return {}
    finally:
        try:
            cur.close()
        except Exception:
            pass


def register_query(query_id: str, ds: dict, db_code: str, sql: str, conn, dialect: str):
    if not query_id:
        return
    identity = _server_identity(conn, dialect)
    with _LOCK:
        _ACTIVE[query_id] = {
            "query_id": query_id,
            "db_code": db_code,
            "dialect": dialect,
            "sql_preview": sql[:500],
            "started_at": _now(),
            "ds": dict(ds),
            **identity,
        }


def unregister_query(query_id: str):
    if not query_id:
        return
    with _LOCK:
        _ACTIVE.pop(query_id, None)


def list_active_queries():
    with _LOCK:
        return [
            {key: value for key, value in item.items() if key != "ds"}
            for item in sorted(_ACTIVE.values(), key=lambda x: x["started_at"], reverse=True)
        ]


def cancel_query(query_id: str):
    with _LOCK:
        item = _ACTIVE.get(query_id)
        if not item:
            return {"cancelled": False, "message": "query_id 不存在或查询已结束"}
        info = dict(item)
    dialect = info["dialect"]
    conn = None
    try:
        conn = _build_connection(info["ds"])
        cur = conn.cursor()
        try:
            if dialect == "mysql" and info.get("server_pid"):
                cur.execute(f"KILL QUERY {int(info['server_pid'])}")
            elif dialect in ("postgres", "gaussdb") and info.get("server_pid"):
                cur.execute("SELECT pg_cancel_backend(%s)", (int(info["server_pid"]),))
            elif dialect == "oracle" and info.get("sid") and info.get("serial") is not None:
                cur.execute(f"ALTER SYSTEM KILL SESSION '{int(info['sid'])},{int(info['serial'])}'")
            else:
                return {
                    "cancelled": False,
                    "message": f"{dialect} 暂不支持服务端取消，请等待语句超时",
                }
        finally:
            cur.close()
        return {"cancelled": True, "query_id": query_id, "dialect": dialect}
    except Exception as exc:
        return {
            "cancelled": False,
            "query_id": query_id,
            "message": f"取消失败: {type(exc).__name__}: {exc}",
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
