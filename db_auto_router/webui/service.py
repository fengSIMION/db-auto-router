# -*- coding: utf-8 -*-
"""Application service for the local DataPilot Web API."""
from __future__ import annotations

import subprocess
import sys
import json
from pathlib import Path

from db_auto_router import audit, console, health_store, pool
from db_auto_router.webui.schemas import (
    BrowseRequest,
    DatasourceInput,
    DatasourceRef,
    DatasourceUpdate,
    DriverInstallRequest,
    QueryRequest,
    TestConnectionRequest,
)


def ok(data=None, **meta):
    return {"ok": True, "data": data, "meta": meta}


def fail(code: str, message: str, **meta):
    return {"ok": False, "error": {"code": code, "message": message}, "meta": meta}


class ConsoleService:
    def __init__(self, backend):
        self.backend = backend

    def backend_info(self):
        backend = self.backend
        return ok({
            "kind": backend.kind,
            "desc": backend.desc,
            "desc_short": backend.desc_short,
            "fingerprint": backend.fingerprint(),
            "fingerprint_text": backend.fingerprint_text(),
            "can_refresh": backend.kind == "mysql",
            "has_write_confirm": (
                backend.has_write_confirm() if backend.kind == "mysql" else True
            ),
            "pool": pool.pool_stats(),
        })

    def set_ui_theme(self, dark: bool):
        """Persist effective theme so the native shell can match its title bar."""
        from db_auto_router.runtime_paths import application_base_dir

        path = application_base_dir() / "ui-theme.json"
        try:
            path.write_text(json.dumps({"dark": bool(dark)}), encoding="utf-8")
        except OSError as exc:
            return fail("theme_write_failed", f"无法写入主题文件：{exc}")
        return ok({"dark": bool(dark)})

    def open_workspace(self, dir: str):
        """Open a workspace directory in the OS file manager (GUI convenience)."""
        raw = (dir or "").strip()
        if not raw or raw == "*":
            return fail("not_a_directory", "该工作空间不是本地目录，无法打开")
        path = Path(raw).expanduser()
        if not path.is_dir():
            return fail("not_a_directory", f"目录不存在：{raw}")
        target = str(path.resolve())
        if sys.platform == "win32":
            cmd = ["explorer.exe", target]
        elif sys.platform == "darwin":
            cmd = ["open", target]
        else:
            cmd = ["xdg-open", target]
        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            return fail("open_failed", f"无法打开目录：{exc}")
        return ok({"dir": target})

    def _row_to_dto(self, row):
        d, name, code, db_type, url, user, schema, is_default, write_confirm = row
        password = self.backend.fetch_pwd(d, code)
        return {
            "dir": d,
            "name": name,
            "code": code,
            "type": db_type,
            "url": url,
            "user": user,
            "schema": schema or "",
            "default": int(is_default or 0),
            "confirm": int(write_confirm if write_confirm is not None else 1),
            "has_password": bool(password),
            "health": health_store.get_health(d, code),
            "pool": pool.pool_stats_for({
                "db_type": db_type,
                "conn_url": url,
                "db_code": code,
                "db_user": user,
                "db_password": password,
            }),
        }

    def health_info(self):
        return ok({
            "items": health_store.all_health(),
            "pool": pool.pool_stats(),
        })

    def audit_logs(self, limit=100, tool=None, db_code=None, days=None,
                   project_name=None, workspace_dir=None):
        try:
            result = audit.read_audit_entries(
                limit, tool, db_code, days, project_name, workspace_dir
            )
        except Exception as exc:
            return fail("AUDIT_LOG_FAILED", f"{type(exc).__name__}: {exc}")
        return ok(result)

    def list_datasources(self):
        try:
            rows = self.backend.fetch_all()
        except Exception as exc:
            return fail(
                "CONFIG_BACKEND_ERROR",
                f"读取配置库失败：{type(exc).__name__}: {exc}",
            )
        return ok([self._row_to_dto(row) for row in rows], total_rows=len(rows))

    def create_datasource(self, payload: DatasourceInput):
        values = payload.model_dump(by_alias=True)
        saved, message = self.backend.save_row(None, values)
        if not saved:
            return fail("DATASOURCE_SAVE_FAILED", message)
        warning = self.backend.bump_version()
        row = next(
            row for row in self.backend.fetch_all()
            if row[0] == values["dir"] and row[2] == values["code"]
        )
        return ok(self._row_to_dto(row), warning=warning)

    def update_datasource(self, payload: DatasourceUpdate):
        values = payload.model_dump(by_alias=True)
        orig = (payload.orig_dir, payload.orig_code)
        if not values.get("pwd"):
            values["pwd"] = self.backend.fetch_pwd(*orig)
        saved, message = self.backend.save_row(orig, values)
        if not saved:
            return fail("DATASOURCE_SAVE_FAILED", message)
        warning = self.backend.bump_version()
        row = next(
            row for row in self.backend.fetch_all()
            if row[0] == values["dir"] and row[2] == values["code"]
        )
        return ok(self._row_to_dto(row), warning=warning)

    def delete_datasource(self, payload: DatasourceRef):
        self.backend.delete_row(payload.dir, payload.code)
        health_store.remove_health(payload.dir, payload.code)
        warning = self.backend.bump_version()
        return ok({"deleted": True}, warning=warning)

    def test_connection(self, payload: TestConnectionRequest):
        password = payload.pwd
        if not password and payload.ref_dir is not None and payload.ref_code is not None:
            password = self.backend.fetch_pwd(payload.ref_dir, payload.ref_code)
        try:
            result = console.probe_connection(
                payload.type, payload.url, payload.user, password, payload.code
            )
        except console.MissingDriverError as exc:
            return fail("MISSING_DRIVER", str(exc), package=exc.package)
        except Exception as exc:
            return fail("CONNECTION_TEST_FAILED", f"{type(exc).__name__}: {exc}")
        if not result.get("connected"):
            if payload.ref_dir is not None and payload.ref_code is not None:
                health_store.record_health(payload.ref_dir, payload.ref_code, {
                    "status": "down",
                    "latency_ms": result.get("latency_ms", 0),
                    "server_version": "",
                    "last_error": result.get("message", ""),
                })
            return fail("CONNECTION_TEST_FAILED", result.get("message", "连接失败"))
        if payload.ref_dir is not None and payload.ref_code is not None:
            health_store.record_health(payload.ref_dir, payload.ref_code, {
                "status": "up",
                "latency_ms": result.get("latency_ms", 0),
                "server_version": result.get("server_version", ""),
                "last_error": "",
            })
        return ok(
            {"connected": True, "message": result.get("message", "连接成功")},
            latency_ms=result.get("latency_ms", 0),
            server_version=result.get("server_version", ""),
        )

    def test_all_connections(self):
        results = []
        for row in self.backend.fetch_all():
            d, _name, code, db_type, url, user, _schema, _default, _confirm = row
            password = self.backend.fetch_pwd(d, code)
            try:
                result = console.probe_connection(db_type, url, user, password, code)
            except console.MissingDriverError as exc:
                result = {
                    "connected": False,
                    "message": str(exc),
                    "latency_ms": 0,
                    "server_version": "",
                }
            except Exception as exc:
                result = {
                    "connected": False,
                    "message": f"{type(exc).__name__}: {exc}",
                    "latency_ms": 0,
                    "server_version": "",
                }
            health_store.record_health(d, code, {
                "status": "up" if result.get("connected") else "down",
                "latency_ms": result.get("latency_ms", 0),
                "server_version": result.get("server_version", ""),
                "last_error": "" if result.get("connected") else result.get("message", ""),
            })
            results.append({
                "dir": d,
                "code": code,
                "connected": bool(result.get("connected")),
                "message": result.get("message", ""),
                "latency_ms": result.get("latency_ms", 0),
                "server_version": result.get("server_version", ""),
            })
        return ok(results, total_rows=len(results))

    def install_driver(self, payload: DriverInstallRequest):
        if payload.package not in set(console.PIP_PKGS.values()):
            return fail("DRIVER_NOT_ALLOWED", f"不允许安装未知包: {payload.package}")
        result = console.install_driver(payload.package)
        if not result.get("ok"):
            return fail("DRIVER_INSTALL_FAILED", result.get("message", "驱动安装失败"), result=result)
        return ok(result)

    def _datasource(self, ref: DatasourceRef):
        for row in self.backend.fetch_all():
            if row[0] == ref.dir and row[2] == ref.code:
                return console.row_to_datasource(
                    row, self.backend.fetch_pwd(ref.dir, ref.code)
                )
        raise KeyError(f"数据源不存在: {ref.dir} / {ref.code}")

    def browse_tables(self, payload: BrowseRequest):
        from db_auto_router.introspection import search_tables_by_keyword

        try:
            ds = self._datasource(payload)
            result = search_tables_by_keyword(
                payload.keyword or "%", ds, payload.code, limit=1000
            )
        except Exception as exc:
            return fail("BROWSE_FAILED", f"表列表加载失败：{type(exc).__name__}: {exc}")
        return ok(result.get("data", []), total_rows=result.get("total_count", 0))

    def browse_schema(self, payload: BrowseRequest):
        from db_auto_router.introspection import get_table_schema

        if not payload.table:
            return fail("TABLE_REQUIRED", "请选择表")
        try:
            ds = self._datasource(payload)
            return ok(get_table_schema(payload.table, ds, payload.code))
        except Exception as exc:
            return fail("BROWSE_FAILED", f"表结构加载失败：{type(exc).__name__}: {exc}")

    def browse_ddl(self, payload: BrowseRequest):
        from db_auto_router.introspection import get_table_ddl

        if not payload.table:
            return fail("TABLE_REQUIRED", "请选择表")
        try:
            ds = self._datasource(payload)
            return ok(get_table_ddl(payload.table, ds, payload.code))
        except Exception as exc:
            return fail("BROWSE_FAILED", f"建表语句加载失败：{type(exc).__name__}: {exc}")

    def browse_indexes(self, payload: BrowseRequest):
        from db_auto_router.introspection import get_table_indexes

        if not payload.table:
            return fail("TABLE_REQUIRED", "请选择表")
        try:
            ds = self._datasource(payload)
            return ok(get_table_indexes(payload.table, ds, payload.code))
        except Exception as exc:
            return fail("BROWSE_FAILED", f"索引加载失败：{type(exc).__name__}: {exc}")

    def browse_preview(self, payload: BrowseRequest):
        if not payload.table:
            return fail("TABLE_REQUIRED", "请选择表")
        ds = None
        try:
            ds = self._datasource(payload)
            sql = console.table_preview_sql(payload.table, ds.get("db_type", ""))
            result = console.execute_browser_read_only(
                sql, ds, payload.code, max_rows=100, summarize=False
            )
        except UnicodeDecodeError as exc:
            return fail(
                "PREVIEW_DECODE_ERROR",
                self._diagnose_decode_error(ds, payload.code, payload.table, exc),
            )
        except Exception as exc:
            return fail("BROWSE_FAILED", f"数据预览失败：{type(exc).__name__}: {exc}")
        return ok(result)

    def _diagnose_decode_error(self, ds, code: str, table: str, exc: Exception) -> str:
        """逐列探测，定位无法解码的具体字段。

        整表预览报 UnicodeDecodeError 时，用户需要知道到底是哪个字段出了问题，
        才能决定排除谁继续看数据。这里对每个字段单独执行一次与预览同范围
        （前 100 行）的查询，同样报解码错误的字段即为问题字段。
        """
        from db_auto_router.introspection import get_table_schema

        db_type = (ds.get("db_type") or "").lower().strip() if ds else ""
        try:
            columns = (get_table_schema(table, ds, code) or {}).get("columns") or []
        except Exception:
            columns = []
        table_quoted = console.quote_browser_identifier(table, db_type)
        bad, checked = [], 0
        for col in columns:
            name = col.get("field")
            if not name:
                continue
            col_quoted = console.quote_browser_identifier(name, db_type)
            if db_type in ("oracle", "dm"):
                sql = f"SELECT * FROM (SELECT {col_quoted} FROM {table_quoted}) WHERE ROWNUM <= 100"
            else:
                sql = f"SELECT {col_quoted} FROM {table_quoted} LIMIT 100"
            try:
                console.execute_browser_read_only(sql, ds, code, max_rows=100, summarize=False)
                checked += 1
            except UnicodeDecodeError:
                bad.append(f"{name}（{col.get('type') or '未知类型'}）")
            except Exception:
                pass
        if bad:
            return (
                f"表 {table} 前 100 行数据验证失败，无法解码的字段：{'、'.join(bad)}。\n"
                f"原始错误：{exc}\n"
                f"其余 {checked} 个字段可正常读取，可在“SQL 查询”中排除上述字段查看数据。"
            )
        if columns and checked == 0:
            return f"表 {table} 前 100 行数据整表均无法解码（所有字段验证失败）。\n原始错误：{exc}"
        return f"表 {table} 前 100 行数据无法解码，且未能定位到具体字段。\n原始错误：{exc}"

    def browse_query(self, payload: QueryRequest):
        try:
            ds = self._datasource(payload)
            result = console.execute_browser_read_only(
                payload.sql, ds, payload.code, max_rows=1000, summarize=False
            )
        except UnicodeDecodeError as exc:
            return fail(
                "QUERY_DECODE_ERROR",
                f"查询结果含有当前客户端字符集无法解码的数据（{exc}）。"
                "请尝试排除相关列，或用 export_csv 导出处理。",
            )
        except Exception as exc:
            return fail("QUERY_FAILED", f"{type(exc).__name__}: {exc}")
        return ok(result)

    def init_config(self, payload):
        saved, message = self.backend.init_schema()
        if not saved:
            return fail("CONFIG_INIT_FAILED", message)
        return ok({"initialized": True, "message": message})
