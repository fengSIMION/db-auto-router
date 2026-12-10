# -*- coding: utf-8 -*-
"""Data source configuration backends shared by Tk and Web UI."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from db_auto_router import config as cfg
from db_auto_router.drivers import connect_mysql
from db_auto_router.secrets_store import protect_secret, unprotect_secret


_CONNECT_ERRNOS = {1045, 1698, 2002, 2003, 2005, 2006, 2013}


class SqliteBackend:
    """SQLite 本地文件配置库（datasources.db）"""
    kind = "sqlite"

    def __init__(self):
        self.path = cfg.SQLITE_DB_PATH

    @property
    def desc(self):
        return f"SQLite 本地文件 {self.path}"

    @property
    def desc_short(self):
        """窗口标题/弹窗横幅/状态栏用的短描述：只留文件名，不带全路径。

        全路径留给诊断类提示（读取失败、刷新完成、删除确认、一键初始化）——那些是
        弹窗、会换行，路径越完整越容易定位"到底连的是哪个库"（换机器拷贝文件夹后
        尤其如此）。而标题栏和横幅是单行标签，全路径只会被截断，看着还是一长条。
        """
        return f"SQLite 数据库：{Path(self.path).name}"

    @property
    def desc_color(self):
        return "#1B5E9E"   # 蓝色

    def _conn(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        c = sqlite3.connect(self.path, timeout=10)
        c.execute("""CREATE TABLE IF NOT EXISTS mcp_datasource_config (
            dir_path TEXT NOT NULL DEFAULT '*', db_name TEXT, db_code TEXT NOT NULL,
            db_type TEXT NOT NULL, conn_url TEXT NOT NULL, db_user TEXT NOT NULL,
            db_password TEXT NOT NULL, db_schema TEXT, is_default INTEGER DEFAULT 0,
            write_confirm INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (dir_path, db_code))""")
        # 老配置库补 db_schema / write_confirm 列（与 MCP 侧共用同一实现，避免 DDL 漂移）
        from db_auto_router.datasources import upgrade_sqlite_config_schema
        upgrade_sqlite_config_schema(c)
        c.commit()
        return c

    def initialize(self):
        """Create the SQLite configuration database and schema if needed."""
        self._conn().close()

    def fetch_all(self):
        c = self._conn()
        try:
            # 行形状（9 字段，MysqlBackend 同口径）：... is_default, write_confirm
            # 排序：工作空间分组（组按组内最新创建时间倒序），组内按创建时间倒序——
            # 最新创建的数据源排在第一条，同一工作空间的相邻；老行 created_at 为空串，
            # 排在有创建时间的行之后，再按默认源、名称稳定排序
            return c.execute("SELECT dir_path, db_name, db_code, db_type, conn_url,"
                             " db_user, db_schema, is_default, write_confirm"
                             " FROM mcp_datasource_config t"
                             " ORDER BY (SELECT MAX(created_at) FROM mcp_datasource_config g"
                             "           WHERE g.dir_path = t.dir_path) DESC,"
                             " t.created_at DESC, t.is_default DESC, t.db_code").fetchall()
        finally:
            c.close()

    def fetch_pwd(self, d, code):
        c = self._conn()
        try:
            r = c.execute("SELECT db_password FROM mcp_datasource_config"
                          " WHERE dir_path=? AND db_code=?", (d, code)).fetchone()
            return unprotect_secret(r[0]) if r else ""
        finally:
            c.close()

    def save_row(self, orig, v):
        """orig=None 新增；否则 (dir, code) 为旧行主键。返回 (ok, 错误信息)"""
        c = self._conn()
        try:
            # v4.9：保存前预检（目录+名称唯一、同目录默认唯一）。规则在
            # datasources.check_datasource_conflict 只写一份，GUI 与 CLI 共用。
            # 走已打开的连接，不额外开连接；主键约束继续兜底
            from db_auto_router.datasources import check_datasource_conflict
            err = check_datasource_conflict(
                lambda sql, p: c.execute(sql, p).fetchall(), orig, v)
            if err:
                return False, err
            if orig is None:
                from db_auto_router.datasources import created_at_now
                c.execute("INSERT INTO mcp_datasource_config (dir_path, db_name, db_code,"
                          " db_type, conn_url, db_user, db_password, db_schema, is_default,"
                          " write_confirm, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (v["dir"], v["name"], v["code"], v["type"], v["url"],
                           v["user"], protect_secret(v["pwd"]), v.get("schema", ""), v["default"],
                           v["confirm"], created_at_now()))
            else:
                c.execute("UPDATE mcp_datasource_config SET dir_path=?, db_name=?, db_code=?,"
                          " db_type=?, conn_url=?, db_user=?, db_password=?, db_schema=?,"
                          " is_default=?, write_confirm=? WHERE dir_path=? AND db_code=?",
                          (v["dir"], v["name"], v["code"], v["type"], v["url"],
                           v["user"], protect_secret(v["pwd"]), v.get("schema", ""), v["default"],
                           v["confirm"], orig[0], orig[1]))
            c.commit()
            return True, ""
        except sqlite3.IntegrityError:
            return False, f"已存在同一工作空间下同数据库名称的记录：工作空间={v['dir']!r}, 数据库名称={v['code']!r}"
        finally:
            c.close()

    def delete_row(self, d, code):
        c = self._conn()
        try:
            c.execute("DELETE FROM mcp_datasource_config WHERE dir_path=? AND db_code=?",
                      (d, code))
            c.commit()
        finally:
            c.close()

    def bump_version(self):
        """SQLite 靠文件 mtime 被动感知，无需版本号（写操作本身即更新 mtime）"""

    def fingerprint(self):
        """变更指纹：主文件 + -wal + -shm 取最大 mtime_ns（与 MCP 侧同口径）"""
        latest = -1
        for suffix in ("", "-wal", "-shm"):
            try:
                latest = max(latest, os.stat(self.path + suffix).st_mtime_ns)
            except OSError:
                continue
        return latest

    def fingerprint_text(self):
        import datetime
        fp = self.fingerprint()
        if fp < 0:
            return "文件尚未创建"
        return "最后修改: " + datetime.datetime.fromtimestamp(fp / 1e9)\
            .strftime("%Y-%m-%d %H:%M:%S")


class MysqlBackend:
    """MySQL 配置库直写（.env 的 MCP_CONFIG_* 连接信息）"""
    kind = "mysql"

    def __init__(self):
        self.host = cfg.CFG_HOST
        self.port = cfg.CFG_PORT
        self.user = cfg.CFG_USER
        self.pwd = cfg.CFG_PWD
        self.db = cfg.CFG_DB

    @property
    def desc(self):
        return f"MySQL 配置库 {self.host}:{self.port}/{self.db}"

    @property
    def desc_short(self):
        # MySQL 的 desc 本来就是"主机:端口/库名"，够短，不需要再缩
        return self.desc

    @property
    def desc_color(self):
        return "#B35400"   # 橙色

    def _conn(self):
        try:
            return connect_mysql(
                host=self.host, port=self.port, user=self.user, password=self.pwd,
                database=self.db, charset="utf8mb4",
                connection_timeout=cfg.CONNECT_TIMEOUT, autocommit=True)
        except ImportError as e:
            raise RuntimeError("缺少驱动：pip install mysql-connector-python") from e

    # 列探测结果缓存（v4.4 db_schema / v4.6 write_confirm）：None=未探测。老配置库没这些列时，
    # GUI 仍正常维护其余字段——与 MCP 侧 datasources.mysql_config_has_column 同口径
    # （探测实现共用一份，不在这里再写一遍 information_schema 查询）。
    _columns = {}

    def has_column(self, column, conn=None):
        """探测配置库是否已有某一列。

        conn 由调用方传入时复用该连接（fetch_all 用）：原来 has_db_schema() 与
        has_write_confirm() 各自 _conn() 开一条、主查询再开一条，一次列表读要开
        三条 MySQL 连接，而类级 _columns 缓存只在进程内有效——每次双击都是新进程，
        缓存对启动路径毫无帮助。不传 conn 时才自开一条，连接生命周期归调用方。
        """
        if column in MysqlBackend._columns:
            return MysqlBackend._columns[column]
        own = conn is None
        if own:
            try:
                conn = self._conn()
            except Exception:
                MysqlBackend._columns[column] = False
                return False
        try:
            # 与 MCP 侧 datasources.mysql_config_has_column 同口径（共用一份实现，
            # 不在这里内联 information_schema 查询，否则两处探测会漂移）
            from db_auto_router.datasources import mysql_config_has_column
            MysqlBackend._columns[column] = mysql_config_has_column(conn, column)
        except Exception:
            MysqlBackend._columns[column] = False
        finally:
            if own:
                conn.close()
        return MysqlBackend._columns[column]

    def has_db_schema(self):
        return self.has_column("db_schema")

    def has_write_confirm(self):
        return self.has_column("write_confirm")

    def has_created_at(self):
        return self.has_column("created_at")

    def fetch_all(self):
        # 一条连接走完列探测 + 列表查询：原来两次 has_column 各开一条、主查询再开
        # 一条，共三条连接（见 has_column 注释）。
        c = self._conn()
        try:
            has_schema = self.has_column("db_schema", conn=c)
            has_confirm = self.has_column("write_confirm", conn=c)
            cur = c.cursor(dictionary=True)
            # 缺列时按旧列清单查，字典游标 + .get 自动补空，无需按位置插占位
            cols = ["dir_path", "db_name", "db_code", "db_type", "conn_url", "db_user"]
            if has_schema:
                cols.append("db_schema")
            # 列顺序与 SqliteBackend 保持一致（is_default 在前、write_confirm 在后），
            # 行形状（9 字段）以下方元组构造为准——位置解包的消费方
            # （_apply_rows / on_edit / on_delete / on_test）都按这个顺序取
            cols.append("is_default")
            if has_confirm:
                cols.append("write_confirm")
            # 排序与 SqliteBackend 同口径：工作空间分组（组按组内最新创建时间倒序），
            # 组内创建时间倒序；缺 created_at 列（老库且补列失败）时退回旧口径
            if self.has_column("created_at", conn=c):
                cur.execute(f"SELECT {', '.join(cols)} FROM mcp_datasource_config t"
                            " ORDER BY (SELECT MAX(created_at) FROM mcp_datasource_config g"
                            "           WHERE g.dir_path = t.dir_path) DESC,"
                            " t.created_at DESC, t.is_default DESC, t.db_code")
            else:
                cur.execute(f"SELECT {', '.join(cols)} FROM mcp_datasource_config"
                            " ORDER BY dir_path, is_default DESC, db_code")
            # 行形状与 SqliteBackend 一致（9 字段）；缺列时补安全默认
            # （schema='' / write_confirm=1=需审核），保证上层解包不炸
            rows = [(r["dir_path"], r["db_name"], r["db_code"], r["db_type"],
                     r["conn_url"], r["db_user"], r.get("db_schema") or "",
                     r["is_default"],
                     1 if r.get("write_confirm") is None else int(r["write_confirm"]))
                    for r in cur.fetchall()]
            cur.close()
            return rows
        finally:
            c.close()

    def fetch_pwd(self, d, code):
        c = self._conn()
        try:
            cur = c.cursor()
            cur.execute("SELECT db_password FROM mcp_datasource_config"
                        " WHERE dir_path=%s AND db_code=%s", (d, code))
            r = cur.fetchone()
            cur.close()
            return unprotect_secret(r[0]) if r else ""
        finally:
            c.close()

    def save_row(self, orig, v):
        c = self._conn()
        try:
            from db_auto_router.datasources import (
                check_datasource_conflict,
                created_at_now,
                ensure_mysql_created_at_column,
                ensure_mysql_password_column,
            )

            ensure_mysql_password_column(c)
            cur = c.cursor()
            # v4.9：保存前预检，同 SqliteBackend。占位符换成就近的 %s，

            def _fetch(sql, params):
                cur.execute(sql, params)
                return cur.fetchall()

            err = check_datasource_conflict(_fetch, orig, v, ph="%s")
            if err:
                return False, err
            sql_set = ("dir_path=%s, db_name=%s, db_code=%s, db_type=%s, conn_url=%s,"
                       " db_user=%s, db_password=%s")
            vals = (v["dir"], v["name"], v["code"], v["type"], v["url"],
                    v["user"], protect_secret(v["pwd"]))
            if self.has_db_schema():
                sql_set += ", db_schema=%s"
                vals += (v.get("schema", ""),)
            sql_set += ", is_default=%s"
            vals += (v["default"],)
            # v4.6：write_confirm 缺列时跳过该列（勾选暂不生效，对话框里会禁用并提示）
            if self.has_write_confirm():
                sql_set += ", write_confirm=%s"
                vals += (v["confirm"],)
            if orig is None:
                # 新增记录写入创建时间：老库先尽力补列（无 ALTER 权限则跳过，排序退回旧口径）
                ensure_mysql_created_at_column(c)
                MysqlBackend._columns.pop("created_at", None)
                if self.has_created_at():
                    sql_set += ", created_at=%s"
                    vals += (created_at_now(),)
                cur.execute(f"INSERT INTO mcp_datasource_config SET {sql_set}", vals)
            else:
                cur.execute(f"UPDATE mcp_datasource_config SET {sql_set}"
                            " WHERE dir_path=%s AND db_code=%s",
                            vals + (orig[0], orig[1]))
            c.commit()
            cur.close()
            return True, ""
        except Exception as e:
            msg = str(e)
            if "Duplicate entry" in msg:
                return False, f"已存在同一工作空间下同数据库名称的记录：工作空间={v['dir']!r}, 数据库名称={v['code']!r}"
            if not self.has_db_schema() and "db_schema" in msg:
                return False, ("配置库缺少 db_schema 列，请先在 mcp 库执行：\n"
                               "ALTER TABLE mcp_datasource_config ADD COLUMN db_schema"
                               " varchar(128) NULL;")
            return False, f"{type(e).__name__}: {e}"
        finally:
            c.close()

    def delete_row(self, d, code):
        c = self._conn()
        try:
            cur = c.cursor()
            cur.execute("DELETE FROM mcp_datasource_config WHERE dir_path=%s AND db_code=%s",
                        (d, code))
            c.commit()
            cur.close()
        finally:
            c.close()

    def bump_version(self):
        """写完配置版本号 +1，MCP 侧下一次查询自动感知。

        DDL 与 bump SQL 统一走 datasources.bump_mysql_config_version()——这是唯一实现，
        此处不再内联一份（否则与 MCP 侧 _mysql_probe_version 的三处 DDL 会漂移）。
        失败仅告警：配置本身已写入成功，最坏情况是 MCP 晚一点才感知。
        """
        from db_auto_router.datasources import bump_mysql_config_version
        return bump_mysql_config_version()

    def fingerprint(self):
        """变更指纹：mcp_config_meta 版本号（探测失败返回 None）"""
        try:
            c = self._conn()
            try:
                cur = c.cursor()
                cur.execute("SELECT version FROM mcp_config_meta WHERE id=1")
                r = cur.fetchone()
                cur.close()
                return int(r[0]) if r else 0
            finally:
                c.close()
        except Exception:
            return None

    def fingerprint_text(self):
        fp = self.fingerprint()
        return f"配置版本号: v{fp}" if fp is not None else "版本号不可用（退回全量重读模式）"

    # ---- v4.7 配置表缺失自愈：探测 + 一键初始化（小白向）----
    def _server_conn(self):
        """连 MySQL 服务器本身（不带 database）——建库 / SHOW DATABASES 用。"""
        return connect_mysql(
            host=self.host, port=self.port, user=self.user, password=self.pwd,
            charset="utf8mb4", connection_timeout=cfg.CONNECT_TIMEOUT)

    def database_exists(self):
        c = self._server_conn()
        try:
            cur = c.cursor()
            cur.execute("SHOW DATABASES LIKE %s", (self.db,))
            ok = cur.fetchone() is not None
            cur.close()
            return ok
        finally:
            c.close()

    def table_exists(self):
        """配置库里是否已有 mcp_datasource_config 表（连不上会抛异常，由调用方归类）。"""
        c = self._conn()
        try:
            cur = c.cursor()
            cur.execute("SELECT COUNT(*) FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA=%s AND TABLE_NAME='mcp_datasource_config'",
                        (self.db,))
            n = cur.fetchone()[0]
            cur.close()
            return bool(n)
        finally:
            c.close()

    def classify_problem(self, err):
        """把 fetch_all 的失败归类，供上层决定弹什么框。
        返回 'no_database' / 'no_table' / 'no_connect' / 'other'。
        只在 mysql 后端已失败时调用（后台线程），可再探一两次库。"""
        # 明显的连接/权限类错误号直接判死刑，避免白白再等一次连接超时
        if getattr(err, "errno", None) in _CONNECT_ERRNOS:
            return "no_connect"
        try:
            if not self.database_exists():
                return "no_database"
        except Exception:
            return "no_connect"
        try:
            return "other" if self.table_exists() else "no_table"
        except Exception:
            return "no_connect"

    def init_schema(self):
        """一键初始化配置库：库不存在则建库，再幂等建 mcp_datasource_config +
        mcp_config_meta 两张表。返回 (ok, 消息)。CREATE IF NOT EXISTS、绝不 DROP，
        已存在的内容原样不动。"""
        try:
            import mysql.connector
        except ImportError:
            return False, "缺少驱动：pip install mysql-connector-python"
        # 1) 连服务器，库不存在就建
        try:
            srv = self._server_conn()
        except Exception as e:
            return False, (f"无法连接 MySQL 服务器 {self.host}:{self.port}\n"
                           f"{type(e).__name__}: {e}\n\n"
                           f"请确认 MySQL 已启动，且 .env 的 MCP_CONFIG_* 连接信息正确。")
        try:
            cur = srv.cursor()
            cur.execute("SHOW DATABASES LIKE %s", (self.db,))
            db_existed = cur.fetchone() is not None
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{self.db}` "
                        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            srv.commit()
            cur.close()
            created_db = not db_existed
        except Exception as e:
            return False, f"创建/确认配置库 {self.db} 失败：{type(e).__name__}: {e}"
        finally:
            srv.close()
        # 2) 连到配置库建表（DDL 收敛在 datasources.ensure_mysql_config_schema）
        try:
            conn = self._conn()
        except Exception as e:
            return False, f"无法连接配置库 {self.desc}\n{type(e).__name__}: {e}"
        try:
            from db_auto_router.datasources import ensure_mysql_config_schema
            ensure_mysql_config_schema(conn)
        except Exception as e:
            return False, f"创建配置表失败：{type(e).__name__}: {e}\n\n可手动执行 docs/mysql_config.sql"
        finally:
            conn.close()
        # 3) 版本号 +1 让 MCP 秒级感知（尽力而为，失败不影响初始化结果）
        from db_auto_router.datasources import bump_mysql_config_version
        bump_mysql_config_version()
        msg = (f"已初始化配置库 {self.host}:{self.port}/{self.db}\n"
               f"  · {'新建了配置库 ' + self.db if created_db else '配置库已存在'}\n"
               f"  · 创建/确认 mcp_datasource_config（数据源配置表）\n"
               f"  · 创建/确认 mcp_config_meta（版本号表）")
        return True, msg


def get_backend(forced=None):
    """选择存储后端：--backend 参数优先，否则跟随 .env 的 MCP_CONFIG_MODE。
    返回 (backend, 是否为强制覆盖且与 CFG_MODE 不一致)。"""
    kind = (forced or cfg.CFG_MODE).strip().lower()
    if kind not in ("sqlite", "mysql"):
        kind = "sqlite"
    backend = SqliteBackend() if kind == "sqlite" else MysqlBackend()
    return backend, (bool(forced) and kind != cfg.CFG_MODE)


