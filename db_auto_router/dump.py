# -*- coding: utf-8 -*-
"""数据库导出工具：调用原生 CLI (mysqldump/pg_dump) 将数据源导出为 .sql。
支持 MySQL、PostgreSQL、GaussDB；达梦/Oracle 保留后续扩展。"""

__author__ = "fengkeju"
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, urlunsplit

from .datasources import load_datasources
from .jobs import JobCancelled
from .runtime_paths import resource_dir
from .util import parse_mysql_url
from .logcfg import logger


class DumpError(Exception):
    """导出失败的基类"""
    pass


class UnsupportedDialectError(DumpError):
    """当前方言尚未实现 dump 能力"""
    pass


# Phase 1 支持的方言白名单。抽成模块级函数是为了让工具层能在**弹确认框之前**
# 就调用它——原先方言检查长在 dump_database 内部，用户已经批准了
# "mysqldump xxx → D:/out/x.sql"、输出目录也已 mkdir 出来，才被告知
# "仅支持 MySQL"。让用户批准一个必然跑不了的操作属于确认疲劳，
# 几次之后用户就会养成"看到确认框就点接受"的习惯，真正的危险操作反而被放过。
SUPPORTED_DUMP_DIALECTS = ("mysql", "postgres", "gaussdb")


def ensure_supported_dialect(dialect: str) -> None:
    """方言不在支持范围即抛 UnsupportedDialectError（幂等，可重复调用）。"""
    if dialect not in SUPPORTED_DUMP_DIALECTS:
        raise UnsupportedDialectError(
            f"dump_database 仅支持 MySQL、PostgreSQL、GaussDB，当前为 {dialect!r}。"
            f"达梦/Oracle 将在后续版本加入。"
        )


class CliMissingError(DumpError):
    """本机找不到对应的 CLI 工具"""
    pass


def _cli_missing_hint(tool: str) -> str:
    """CLI 缺失时的补救指引：Windows 靠内置版本或安装客户端，macOS 用 Homebrew。"""
    if sys.platform == "darwin":
        install = "brew install mysql-client" if tool == "mysqldump" else "brew install libpq"
        return f"找不到 {tool}（系统 PATH 中不存在）。请安装后重试，例如：{install}。"
    client = "MySQL" if tool == "mysqldump" else "PostgreSQL"
    return (
        f"找不到 {tool}（EXE 内置版本缺失，系统 PATH 中也不存在）。"
        f"请重新打包 DataPilot，或安装 {client} Client 并确认 {tool}.exe 在 PATH 中。"
    )


class CredentialLookupError(DumpError):
    """无法从配置库中找到该 db_code 的连接信息"""
    pass


def _dump_env(pwd: str, dialect: str = "mysql") -> dict:
    """Pass credentials through environment variables, never argv."""
    env = dict(os.environ)
    env.pop("MYSQL_PWD", None)
    env.pop("PGPASSWORD", None)
    if pwd:
        if dialect in ("postgres", "gaussdb"):
            env["PGPASSWORD"] = pwd
        else:
            env["MYSQL_PWD"] = pwd
    return env


def _resolve_mysqldump(cli_path: Optional[str] = None) -> Optional[str]:
    """Resolve explicit, bundled, then PATH mysqldump in that order."""
    if cli_path:
        return cli_path
    base = resource_dir()
    candidates = (
        base / "mysql-client" / "mysqldump.exe",
        base / "packaging" / "vendor" / "mysql-client" / "mysqldump.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which("mysqldump")


def _resolve_pg_dump(cli_path: Optional[str] = None) -> Optional[str]:
    """Resolve explicit, bundled, then PATH pg_dump in that order."""
    if cli_path:
        return cli_path
    base = resource_dir()
    candidates = (
        base / "pg-client" / "pg_dump.exe",
        base / "packaging" / "vendor" / "pg-client" / "pg_dump.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which("pg_dump")


def _sanitize_pg_dsn(url: str) -> str:
    """Remove credentials from a libpq DSN while preserving connection options."""
    url = (url or "").strip()
    if url.startswith(("postgresql://", "postgres://")):
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        if ":" in host:
            host = f"[{host}]"
        netloc = host
        if parsed.port:
            netloc += f":{parsed.port}"
        return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, ""))

    if "=" in url:
        kept = []
        for part in shlex.split(url):
            if "=" not in part:
                kept.append(part)
                continue
            key, value = part.split("=", 1)
            if key.lower() in ("user", "password"):
                continue
            kept.append(f"{key}={value}")
        return shlex.join(kept) if kept else "dbname=postgres"

    host, separator, rest = url.partition(":")
    if separator and rest.split("/", 1)[0].isdigit():
        port, _, dbname = rest.partition("/")
    else:
        host, port, dbname = url or "127.0.0.1", "5432", ""
    host = host or "127.0.0.1"
    port = port or "5432"
    dbname = dbname or "postgres"
    return f"host={shlex.quote(host)} port={port} dbname={shlex.quote(dbname)}"


def _build_pg_dump_argv(*, ds: Dict[str, str],
                        include_data: bool, exclude_patterns: Optional[List[str]],
                        routines: bool, charset: str, cli_path: Optional[str],
                        tables: Optional[List[str]] = None,
                        no_create_info: bool = False) -> List[str]:
    """Build a pg_dump command without putting credentials in argv."""
    cli = _resolve_pg_dump(cli_path)
    if not cli:
        raise CliMissingError(_cli_missing_hint("pg_dump"))

    dsn = _sanitize_pg_dsn(ds["conn_url"])
    argv = [
        cli,
        f"--dbname={dsn}",
        f"--username={ds['db_user']}",
        "--no-password",
        "--format=plain",
        f"--encoding={charset}",
    ]
    if not include_data:
        argv.append("--schema-only")
    if no_create_info:
        argv.append("--data-only")
    if exclude_patterns:
        for pattern in exclude_patterns:
            argv.append(f"--exclude-table={pattern if '.' in pattern else '*.' + pattern}")
    if tables:
        for table in tables:
            argv.append(f"--table={table}")
    return argv


def _build_dump_argv(*, ds: Dict[str, str],
                     include_data: bool, exclude_patterns: Optional[List[str]],
                     routines: bool, charset: str, cli_path: Optional[str],
                     tables: Optional[List[str]] = None,
                     no_create_info: bool = False) -> List[str]:
    dialect = (ds.get("db_type") or "").lower().strip()
    if dialect in ("postgres", "gaussdb"):
        return _build_pg_dump_argv(
            ds=ds,
            include_data=include_data,
            exclude_patterns=exclude_patterns,
            routines=routines,
            charset=charset,
            cli_path=cli_path,
            tables=tables,
            no_create_info=no_create_info,
        )
    return _build_mysqldump_argv(
        ds=ds,
        include_data=include_data,
        exclude_patterns=exclude_patterns,
        routines=routines,
        charset=charset,
        cli_path=cli_path,
        tables=tables,
        no_create_info=no_create_info,
    )


def _build_mysqldump_argv(*, ds: Dict[str, str],
                           include_data: bool, exclude_patterns: Optional[List[str]],
                           routines: bool, charset: str, cli_path: Optional[str],
                           tables: Optional[List[str]] = None,
                           no_create_info: bool = False) -> List[str]:
    """构造 mysqldump argv（不含 shell=True，杜绝注入；不含密码）。

    密码一律通过 _dump_env() 以 MYSQL_PWD 环境变量传递，不出现在 argv 里。

    参数：
    - include_data: False 时加 --no-data（只导结构）
    - exclude_patterns: 展开为 --ignore-table=DB.xxx（整表排除，含结构）
    - tables: 只导这些表；None 表示导全库
    - no_create_info: True 时只导数据不导结构（种子表数据段用）

    返回格式：[cli_abs_path, -h, HOST, -P, PORT, -u, USER, ...flags..., DB, [tables...]]
    """
    cli = _resolve_mysqldump(cli_path)
    if not cli:
        # 注意：cli_path 只是本模块内部函数的逃生舱，MCP 工具 dump_database 并未暴露该参数，
        # 所以这里不能提示"传 cli_path"——调用方照做会直接报未知参数。
        # 给一条 MCP 调用方真正能执行的补救动作。
        raise CliMissingError(_cli_missing_hint("mysqldump"))

    parsed = parse_mysql_url(ds["conn_url"])
    host = parsed["host"]
    port = parsed["port"]
    db_name = ds["db_code"]  # conn_url 可能不带 db，用 db_code 兜底
    user = ds["db_user"]

    argv = [cli, f"-h{host}", f"-P{port}", f"-u{user}"]
    argv += [
        f"--default-character-set={charset}",
        "--single-transaction",
        "--quick",
        "--set-gtid-purged=OFF",
    ]

    if routines:
        argv += ["--routines", "--events", "--triggers"]

    if not include_data:
        argv.append("--no-data")

    if no_create_info:
        argv.append("--no-create-info")

    if exclude_patterns:
        for pat in exclude_patterns:
            argv.append(f"--ignore-table={db_name}.{pat}")

    argv.append(db_name)
    if tables:
        argv += list(tables)

    return argv


def _run_dump_process(argv, stdout, env, timeout, cancel_event=None, progress_cb=None, output_path=None):
    """Run a dump CLI, supporting cooperative cancellation when requested."""
    if cancel_event is None:
        return subprocess.run(argv, stdout=stdout, stderr=subprocess.PIPE,
                              text=False, timeout=timeout, env=env)

    proc = subprocess.Popen(argv, stdout=stdout, stderr=subprocess.PIPE, env=env)
    started = time.monotonic()
    last_size = -1
    try:
        while proc.poll() is None:
            if cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                raise JobCancelled("整库导出已取消")
            if time.monotonic() - started > timeout:
                proc.kill()
                proc.wait(timeout=5)
                raise subprocess.TimeoutExpired(argv, timeout)
            if progress_cb is not None and output_path is not None:
                try:
                    size = Path(output_path).stat().st_size
                except OSError:
                    size = 0
                if size != last_size:
                    progress_cb(size, None)
                    last_size = size
            time.sleep(0.1)
        _, stderr = proc.communicate()
        return subprocess.CompletedProcess(argv, proc.returncode, stdout=None, stderr=stderr)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def dump_database(*, db_code: str, file_path: Path,
                   include_data: bool = True,
                   seed_only_tables: Optional[List[str]] = None,
                   exclude_patterns: Optional[List[str]] = None,
                   routines: bool = False,
                   charset: str = "utf8mb4",
                   cli_path: Optional[str] = None,
                   cancel_event=None,
                   progress_cb=None) -> Dict[str, Any]:
    """
    将指定数据源的完整结构与（可选）数据导出为一个 .sql 文件。

    Args:
        db_code: 已在 mcp_datasource_config 注册的 db_code
        file_path: 输出的 .sql 文件绝对路径
        include_data: 非种子表是否带数据。True=全库数据；
            False=仅 seed_only_tables 里的表带数据，其余表纯 DDL
        seed_only_tables: 这些表必须带 INSERT（不论 include_data 取值）。
            include_data=True 时它们本就包含在全库数据里，不会重复追加
        exclude_patterns: 要排除的表名列表（展开为 --ignore-table=DB.xxx，整表排除）
        routines: 是否一并导出存储过程/函数/触发器/事件
        charset: 字符集，默认 utf8mb4
        cli_path: 显式指定 mysqldump 绝对路径（可选，缺省走 PATH）

    Returns:
        {file_path, size_bytes, table_count, duration_sec, used_cli, note?}

    Raises:
        UnsupportedDialectError / CliMissingError / CredentialLookupError / DumpError
    """
    t0 = time.time()
    if cancel_event is not None and cancel_event.is_set():
        raise JobCancelled("整库导出已取消")
    file_path = Path(file_path).expanduser().resolve()
    file_path.parent.mkdir(parents=True, exist_ok=True)

    # ---- 1. 查凭据 --------------------------------------------------------
    all_ds = load_datasources(force_refresh=False)
    if db_code not in all_ds:
        raise CredentialLookupError(f"未在配置库中找到 db_code='{db_code}'")
    ds = all_ds[db_code]
    dialect = ds.get("db_type", "").lower().strip()

    ensure_supported_dialect(dialect)

    # ---- 2. 拼 argv & 执行 ------------------------------------------------
    # 语义（与工具 docstring 一致）：
    #   include_data     : 非种子表是否带数据
    #                      True  → 全库数据；False → 仅种子表有数据，其余纯 DDL
    #   seed_only_tables : 这些表必须带 INSERT（不论 include_data 取值）
    #
    # 实现：第一段导「所有表的结构」+（include_data 时）全部数据；
    #       第二段只对种子表 --no-create-info 追补 INSERT。
    #
    # 关键：种子表绝不能进第一段的 --ignore-table。--ignore-table 是整表排除，
    # 会把建表语句一起排掉；而第二段用 --no-create-info 只产 INSERT，
    # 两头一凑种子表就只剩 INSERT 没有 CREATE TABLE，导入新库必然失败。
    # （这正是本函数此前的实际 bug，已用真 mysqldump 复现。）
    dump_env = _dump_env(ds.get("db_password") or "", dialect)

    base_argv = _build_dump_argv(
        ds=ds, include_data=include_data,
        exclude_patterns=exclude_patterns or None,
        routines=routines, charset=charset, cli_path=cli_path,
    )

    logger.info(f"[dump] 开始导出 {db_code} → {file_path}")
    logger.debug(f"[dump] argv: {base_argv}")  # 密码已移至 MYSQL_PWD 环境变量，argv 不含敏感信息
    tmp_path = file_path.with_name(file_path.name + ".part")
    seed_note = None
    try:
        with open(tmp_path, "wb") as fh:
            proc = _run_dump_process(
                base_argv, fh, dump_env, 600, cancel_event, progress_cb, tmp_path,
            )
        if proc.returncode != 0:
            err_msg = proc.stderr.decode("utf-8", errors="replace")
            # 保险起见：万一 stderr 里泄露了密码片段，做一次最小化脱敏
            err_msg = err_msg.replace(ds["db_password"], "***") if ds.get("db_password") else err_msg
            cli_name = Path(base_argv[0]).name
            raise DumpError(f"{cli_name} 退出码 {proc.returncode}\nstderr:\n{err_msg}")
        # ---- 3. 种子表数据段 --------------------------------------------
        # 仅 include_data=False 时需要：True 时第一段已含全部数据，
        # 再补一遍会产生重复 INSERT。所有段都写临时文件，全部成功后才发布。
        if seed_only_tables and include_data:
            seed_note = (f"include_data=True 时全库数据已包含种子表 {list(seed_only_tables)}，"
                         f"未重复追加；如只想让种子表带数据，请设 include_data=False")
        elif seed_only_tables:
            seed_argv = _build_dump_argv(
                ds=ds, include_data=True,
                exclude_patterns=None, routines=False,
                charset=charset, cli_path=cli_path,
                tables=list(seed_only_tables), no_create_info=True,
            )

            logger.info(f"[dump] 追加种子表数据: {seed_only_tables}")
            with open(tmp_path, "ab") as fh:  # append binary
                fh.write(b"\n\n-- ============================================================\n")
                fh.write(b"-- SECTION: Seed Data (standard code tables)\n")
                fh.write(b"-- ============================================================\n\n")
                proc2 = _run_dump_process(
                    seed_argv, fh, dump_env, 300, cancel_event, progress_cb, tmp_path,
                )
            if proc2.returncode != 0:
                err2 = proc2.stderr.decode("utf-8", errors="replace")
                if ds.get("db_password"):
                    err2 = err2.replace(ds["db_password"], "***")
                cli_name = Path(seed_argv[0]).name
                raise DumpError(f"种子表 {cli_name} 失败，退出码 {proc2.returncode}\nstderr:\n{err2}")

        os.replace(tmp_path, file_path)
        if progress_cb is not None:
            progress_cb(file_path.stat().st_size, file_path.stat().st_size, final=True)
    except FileNotFoundError as e:
        raise CliMissingError(f"找不到 mysqldump: {e}") from e
    except subprocess.TimeoutExpired as e:
        raise DumpError("mysqldump 超过执行时限仍未结束，已强制终止") from e
    finally:
        # 失败或中断只清临时文件；已有的正式备份始终保持不变。
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass

    # ---- 4. 统计 & 返回 ---------------------------------------------------
    elapsed = round(time.time() - t0, 2)
    size = file_path.stat().st_size

    # 粗略估计表数量：扫一遍 '^CREATE TABLE'
    table_count = 0
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as fr:
            for line in fr:
                if line.lstrip().startswith("CREATE TABLE"):
                    table_count += 1
    except Exception as e:
        logger.warning(f"[dump] 统计 CREATE TABLE 行数失败: {e}")

    summary = {
        "file_path": str(file_path),
        "size_bytes": size,
        "table_count": table_count,
        "duration_sec": elapsed,
        "used_cli": base_argv[0],
    }
    if seed_note:
        summary["note"] = seed_note
    logger.info(f"[dump] 完成: {summary}")
    return summary
