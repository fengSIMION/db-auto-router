# -*- coding: utf-8 -*-
"""UI-independent datasource console services."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path


PIP_PKGS = {
    "mysql": "mysql-connector-python",
    "dm": "dmPython",
    "postgres": "psycopg2-binary",
    "gaussdb": "psycopg2-binary",
    "oracle": "oracledb",
}


class MissingDriverError(RuntimeError):
    """测试连接时数据库驱动未安装；调用方应提供安装交互。"""

    def __init__(self, db_type: str, package: str):
        self.db_type = db_type
        self.package = package
        super().__init__(f"缺少驱动：{package}")


def _pip_python_executable() -> str:
    """返回适合执行 pip 的 Python；pythonw 优先使用同目录 python.exe。"""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def _text_tail(value, max_chars: int = 4000) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return (value or "").strip()[-max_chars:]


def install_driver(package: str) -> dict:
    """安装固定映射中的数据库驱动，返回 ok/returncode/output/message。"""
    if package not in set(PIP_PKGS.values()):
        raise ValueError(f"不允许安装未知包: {package!r}")

    python_exe = _pip_python_executable()
    if getattr(sys, "frozen", False):
        # 冻结 EXE 里 sys.executable 是 DataPilot.exe 而非 python.exe，
        # "-m pip" 既装不上也加载不进打包环境；直接给出明确提示，
        # 也避免误把参数交给 EXE 入口拉起第二个 GUI 实例。
        return {
            "ok": False,
            "returncode": None,
            "output": "",
            "message": "EXE 版已内置全部数据库驱动，无需安装。若仍提示缺少驱动，说明当前 EXE 打包不完整，请更新到最新版 DataPilot.exe。",
        }
    cmd = [
        python_exe,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        package,
    ]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except subprocess.TimeoutExpired as e:
        output = _text_tail(f"{_text_tail(e.stdout)}\n{_text_tail(e.stderr)}")
        return {
            "ok": False,
            "returncode": None,
            "output": output,
            "message": "驱动安装超时（300 秒）",
        }
    except OSError as e:
        return {
            "ok": False,
            "returncode": None,
            "output": "",
            "message": f"无法启动 pip：{type(e).__name__}: {e}；Python: {python_exe}",
        }

    output = _text_tail((completed.stdout or "") + (completed.stderr or ""))
    ok = completed.returncode == 0
    return {
        "ok": ok,
        "returncode": completed.returncode,
        "output": output,
        "message": "驱动安装成功" if ok else f"驱动安装失败（退出码 {completed.returncode}）",
    }


def row_to_datasource(row, password: str) -> dict:
    """把主窗口的 9 字段数据源行转换为连接引擎使用的配置字典。"""
    _dir, _name, code, db_type, url, user, schema, is_default, write_confirm = row
    return {
        "db_code": code,
        "db_type": db_type,
        "conn_url": url,
        "db_user": user,
        "db_password": password,
        "db_schema": schema or "",
        "is_default": is_default,
        "write_confirm": write_confirm,
    }


def quote_browser_identifier(name: str, dialect: str) -> str:
    """按方言引用标识符；表名来自数据库元数据或用户选择。"""
    if (dialect or "").lower().strip() == "mysql":
        return "`" + name.replace("`", "``") + "`"
    return '"' + name.replace('"', '""') + '"'


def table_preview_sql(table_name: str, dialect: str) -> str:
    quoted = quote_browser_identifier(table_name, dialect)
    if (dialect or "").lower().strip() in ("oracle", "dm"):
        return f"SELECT * FROM (SELECT * FROM {quoted}) WHERE ROWNUM <= 100"
    return f"SELECT * FROM {quoted} LIMIT 100"


def execute_browser_read_only(sql: str, ds: dict, db_code: str, max_rows=None,
                              summarize: bool = True):
    """浏览窗口专用只读入口：与 MCP query 工具共用两层守卫和查询引擎。"""
    from db_auto_router.sqlguard import validate_read_only_sql
    from db_auto_router.astguard import validate_read_statement_ast
    from db_auto_router.readengine import execute_read_only_query

    validate_read_only_sql(sql)
    validate_read_statement_ast(sql, ds.get("db_type", ""))
    return execute_read_only_query(
        sql, ds, db_code, max_rows=max_rows, summarize=summarize
    )


def browser_result_rows(result: dict):
    """把查询引擎的正常/摘要结果统一成 (rows, columns)。"""
    if not isinstance(result, dict):
        raise RuntimeError(f"查询结果格式异常: {type(result).__name__}")
    if result.get("error"):
        raise RuntimeError(str(result["error"]))
    if result.get("summary"):
        return result.get("display_rows", []), result.get("columns", [])
    data = result.get("data", [])
    columns = result.get("columns") or (list(data[0].keys()) if data else [])
    return data, columns


def flatten_table_columns(schema: dict):
    return [
        (
            col.get("field", ""),
            col.get("comment", ""),
            col.get("type", ""),
        )
        for col in schema.get("columns", [])
    ]


def flatten_table_indexes(schema: dict):
    rows = []
    for index in schema.get("indexes", []):
        rows.append((
            index.get("index_name", ""),
            index.get("column_name", ""),
            "是" if index.get("is_unique") else "否",
            "是" if index.get("is_primary") else "否",
            index.get("seq_in_index", ""),
            index.get("index_type", ""),
            index.get("comment", ""),
        ))
    return rows


def _read_server_version(conn, db_type: str) -> str:
    try:
        cur = conn.cursor()
        try:
            if db_type == "mysql":
                cur.execute("SELECT VERSION()")
            elif db_type in ("postgres", "gaussdb"):
                cur.execute("SHOW server_version")
            elif db_type in ("oracle", "dm"):
                cur.execute("SELECT banner FROM v$version WHERE ROWNUM=1")
            else:
                return ""
            row = cur.fetchone()
            return str(row[0]) if row and row[0] else ""
        finally:
            cur.close()
    except Exception:
        return ""


def probe_connection(db_type, url, user, pwd, dbname=""):
    """Test a connection and return latency/version metadata."""
    started = time.perf_counter()
    conn = None
    try:
        if db_type == "mysql":
            from db_auto_router.drivers import connect_mysql
            from db_auto_router.util import parse_mysql_url

            parsed = parse_mysql_url(url)
            conn = connect_mysql(
                host=parsed["host"], port=parsed["port"], user=user,
                password=pwd, database=dbname or None, connection_timeout=8,
            )
        elif db_type in ("postgres", "gaussdb"):
            import psycopg2

            conn = psycopg2.connect(
                dsn=url, user=user, password=pwd, connect_timeout=8,
            )
        elif db_type == "dm":
            # 必须走 drivers.get_driver：它会在导入 dmPython 前注册达梦 DPI 的 DLL 目录。
            # 直接 import dmPython 在 EXE（PyInstaller 冻结）里会因 DLL 搜索路径未注册而失败。
            from db_auto_router.drivers import get_driver

            dm_python = get_driver("dm")
            host, _, rest = url.partition(":")
            port = rest.split("/", 1)[0] or "5236"
            conn = dm_python.connect(
                server=host, port=int(port), user=user, password=pwd,
            )
        elif db_type == "oracle":
            import oracledb

            conn = oracledb.connect(
                user=user, password=pwd, dsn=url,
            )
        else:
            return {
                "connected": False,
                "message": f"暂不支持类型: {db_type}",
                "latency_ms": 0,
                "server_version": "",
            }
        version = _read_server_version(conn, db_type)
        return {
            "connected": True,
            "message": "连接成功（含数据库校验）" if dbname else "连接成功",
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "server_version": version,
        }
    except ImportError as e:
        package = PIP_PKGS.get(db_type)
        if not package:
            return {
                "connected": False,
                "message": f"缺少驱动：{db_type} 的驱动包未配置",
                "latency_ms": 0,
                "server_version": "",
            }
        raise MissingDriverError(db_type, package) from e
    except Exception as e:
        if db_type == "dm":
            from db_auto_router.directconn import explain_dm_connect_error

            message = explain_dm_connect_error(e, url)
        else:
            message = f"{type(e).__name__}: {e}"
        return {
            "connected": False,
            "message": message,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "server_version": "",
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def test_conn(db_type, url, user, pwd, dbname=""):
    """Compatibility wrapper returning the legacy (connected, message) pair."""
    result = probe_connection(db_type, url, user, pwd, dbname)
    return result["connected"], result["message"]


