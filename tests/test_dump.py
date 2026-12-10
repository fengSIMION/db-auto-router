# -*- coding: utf-8 -*-
"""数据库 dump 的文件完整性边界。"""
import os
import subprocess
import sys
import threading

import pytest

from db_auto_router import dump


def _mysql_ds():
    return {
        "db_code": "demo",
        "db_type": "mysql",
        "conn_url": "127.0.0.1:3306",
        "db_user": "root",
        "db_password": "secret",
    }


def test_failed_dump_preserves_existing_target(monkeypatch, tmp_path):
    target = tmp_path / "backup.sql"
    target.write_bytes(b"known-good-backup")

    monkeypatch.setattr(
        dump, "load_datasources",
        lambda force_refresh=False: {"demo": _mysql_ds(), "_default": "demo"},
    )
    monkeypatch.setattr(
        dump.subprocess, "run",
        lambda *_a, **_k: subprocess.CompletedProcess([], 2, stderr=b"dump failed"),
    )

    with pytest.raises(dump.DumpError, match="退出码 2"):
        dump.dump_database(
            db_code="demo", file_path=target, cli_path="mysqldump",
        )

    assert target.read_bytes() == b"known-good-backup"
    assert not target.with_name(target.name + ".part").exists()


def test_bundled_mysqldump_is_preferred_over_path(monkeypatch, tmp_path):
    bundled = tmp_path / "mysql-client" / "mysqldump.exe"
    bundled.parent.mkdir()
    bundled.write_bytes(b"bundled")
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-mysqldump")

    argv = dump._build_mysqldump_argv(
        ds=_mysql_ds(),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="utf8mb4",
        cli_path=None,
    )

    assert argv[0] == str(bundled)


def test_mysqldump_falls_back_to_path(monkeypatch, tmp_path):
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-mysqldump")

    argv = dump._build_mysqldump_argv(
        ds=_mysql_ds(),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="utf8mb4",
        cli_path=None,
    )

    assert argv[0] == "system-mysqldump"


def test_explicit_mysqldump_path_wins(monkeypatch, tmp_path):
    bundled = tmp_path / "mysql-client" / "mysqldump.exe"
    bundled.parent.mkdir()
    bundled.write_bytes(b"bundled")
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)

    argv = dump._build_mysqldump_argv(
        ds=_mysql_ds(),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="utf8mb4",
        cli_path="explicit-mysqldump",
    )

    assert argv[0] == "explicit-mysqldump"


def _pg_ds(url="host=127.0.0.1 port=5432 dbname=demo"):
    return {
        "db_code": "demo",
        "db_type": "postgres",
        "conn_url": url,
        "db_user": "pguser",
        "db_password": "pgsecret",
    }


def test_pg_dump_uses_bundled_binary_and_key_value_dsn(monkeypatch, tmp_path):
    bundled = tmp_path / "pg-client" / "pg_dump.exe"
    bundled.parent.mkdir()
    bundled.write_bytes(b"bundled")
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-pg-dump")

    argv = dump._build_pg_dump_argv(
        ds=_pg_ds(),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="UTF8",
        cli_path=None,
    )

    assert argv[0] == str(bundled)
    assert "--no-password" in argv
    assert "--username=pguser" in argv
    assert any(arg.startswith("--dbname=") and "dbname=demo" in arg for arg in argv)


def test_pg_dump_sanitizes_password_from_uri(monkeypatch, tmp_path):
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-pg-dump")

    argv = dump._build_pg_dump_argv(
        ds=_pg_ds("postgresql://pguser:supersecret@db.example.com:5433/mydb?sslmode=require"),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="UTF8",
        cli_path=None,
    )

    dsn = next(arg.split("=", 1)[1] for arg in argv if arg.startswith("--dbname="))
    assert "supersecret" not in dsn
    assert "pguser" not in dsn
    assert "db.example.com" in dsn
    assert "sslmode=require" in dsn


def test_pg_dump_schema_data_and_table_flags(monkeypatch, tmp_path):
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-pg-dump")

    argv = dump._build_pg_dump_argv(
        ds=_pg_ds(),
        include_data=False,
        exclude_patterns=["audit_*"],
        routines=True,
        charset="UTF8",
        cli_path=None,
        tables=["public.seed"],
        no_create_info=True,
    )

    assert "--schema-only" in argv
    assert "--data-only" in argv
    assert "--exclude-table=*.audit_*" in argv
    assert "--table=public.seed" in argv


def test_pg_dump_falls_back_to_path(monkeypatch, tmp_path):
    monkeypatch.setattr(dump, "resource_dir", lambda: tmp_path)
    monkeypatch.setattr(dump.shutil, "which", lambda name: "system-pg-dump")

    argv = dump._build_pg_dump_argv(
        ds=_pg_ds(),
        include_data=True,
        exclude_patterns=None,
        routines=False,
        charset="UTF8",
        cli_path=None,
    )

    assert argv[0] == "system-pg-dump"


def test_cancel_aware_dump_process_returns_stderr_bytes(tmp_path):
    output = tmp_path / "dump.sql"
    with output.open("wb") as stdout:
        result = dump._run_dump_process(
            [sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(2)"],
            stdout,
            os.environ.copy(),
            5,
            threading.Event(),
        )

    assert result.returncode == 2
    assert result.stderr == b"boom"


def test_dump_env_uses_pgpassword(monkeypatch):
    monkeypatch.delenv("MYSQL_PWD", raising=False)
    monkeypatch.delenv("PGPASSWORD", raising=False)

    env = dump._dump_env("pgsecret", "postgres")

    assert env["PGPASSWORD"] == "pgsecret"
    assert "MYSQL_PWD" not in env


def test_supported_dump_dialects_include_postgres_and_gaussdb():
    assert "postgres" in dump.SUPPORTED_DUMP_DIALECTS
    assert "gaussdb" in dump.SUPPORTED_DUMP_DIALECTS
    dump.ensure_supported_dialect("postgres")
    dump.ensure_supported_dialect("gaussdb")
