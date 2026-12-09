# -*- coding: utf-8 -*-
"""First-run behavior for frozen DataPilot executables."""
import sys
from pathlib import Path
from types import SimpleNamespace

from db_auto_router import configbackend
from db_auto_router.webui import first_run


def test_write_minimal_mysql_env_contains_only_customer_fields(tmp_path):
    env_path = tmp_path / ".env"

    first_run.write_minimal_mysql_env(
        env_path,
        host="db.example.com",
        port=3307,
        user="datauser",
        password='p@ss"word\\line',
    )

    lines = [line for line in env_path.read_text(encoding="utf-8").splitlines() if line]
    keys = [line.split("=", 1)[0] for line in lines]
    assert keys == [
        "MCP_CONFIG_HOST",
        "MCP_CONFIG_PORT",
        "MCP_CONFIG_USER",
        "MCP_CONFIG_PASSWORD",
    ]
    assert "MCP_CONFIG_MODE" not in env_path.read_text(encoding="utf-8")
    assert "MCP_CONFIG_DATABASE" not in env_path.read_text(encoding="utf-8")


def test_mcp_configuration_error_for_mysql_without_env(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")

    assert "MySQL" in first_run.mcp_configuration_error()


def test_mcp_configuration_error_is_none_for_sqlite(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "sqlite")

    assert first_run.mcp_configuration_error() is None


def test_mcp_configuration_error_is_none_when_mysql_env_exists(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")
    (tmp_path / ".env").write_text("MCP_CONFIG_HOST=127.0.0.1\n", encoding="utf-8")

    assert first_run.mcp_configuration_error() is None


def test_sqlite_gui_first_run_initializes_database_and_shortcut(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setenv("MCP_CONFIG_MODE", "sqlite")
    monkeypatch.setenv("MCP_CONFIG_SQLITE_PATH", str(tmp_path / "datasources.db"))
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(tmp_path / "datasources.db"))
    calls = []
    monkeypatch.setattr(first_run, "create_desktop_shortcut", lambda: calls.append("shortcut"))

    assert first_run.ensure_gui_configuration() is True
    assert (tmp_path / "datasources.db").exists()
    assert calls == ["shortcut"]


def test_sqlite_needs_initialization_only_when_database_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    db_path = tmp_path / "datasources.db"
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(db_path))
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "sqlite")

    assert first_run.needs_gui_initialization() is True
    db_path.write_bytes(b"existing-database")
    assert first_run.needs_gui_initialization() is False


def test_mysql_needs_initialization_only_when_env_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")

    assert first_run.needs_gui_initialization() is True
    (tmp_path / ".env").write_text("MCP_CONFIG_HOST=127.0.0.1\n", encoding="utf-8")
    assert first_run.needs_gui_initialization() is False


def test_source_mode_never_needs_frozen_initialization(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert first_run.needs_gui_initialization() is False


def test_source_mode_skips_frozen_first_run(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(first_run, "create_desktop_shortcut", lambda: (_ for _ in ()).throw(AssertionError()))

    assert first_run.ensure_gui_configuration() is True


def test_sqlite_existing_database_is_not_reinitialized(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    db_path = tmp_path / "datasources.db"
    db_path.write_bytes(b"existing-database")
    monkeypatch.setattr(configbackend.cfg, "SQLITE_DB_PATH", str(db_path))
    monkeypatch.setattr(
        configbackend.SqliteBackend,
        "initialize",
        lambda self: (_ for _ in ()).throw(AssertionError("existing database must not be reinitialized")),
    )
    calls = []
    monkeypatch.setattr(first_run, "create_desktop_shortcut", lambda: calls.append("shortcut"))

    assert first_run.ensure_gui_configuration() is True
    assert db_path.read_bytes() == b"existing-database"
    assert calls == ["shortcut"]


def test_mysql_gui_first_run_opens_dialog_and_reloads_env(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")
    calls = []

    def fake_dialog(env_path):
        calls.append(("dialog", env_path))
        first_run.write_minimal_mysql_env(env_path, "127.0.0.1", 3306, "root", "secret")
        return True

    monkeypatch.setattr(first_run, "run_mysql_setup_dialog", fake_dialog)
    monkeypatch.setattr(first_run, "load_project_env", lambda: calls.append(("reload", None)))

    assert first_run.ensure_gui_configuration() is True
    assert (tmp_path / ".env").exists()
    assert calls == [("dialog", tmp_path / ".env"), ("reload", None)]


def test_mysql_gui_first_run_cancel_does_not_continue(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")
    monkeypatch.setattr(first_run, "run_mysql_setup_dialog", lambda env_path: False)

    assert first_run.ensure_gui_configuration() is False
    assert not (tmp_path / ".env").exists()


def test_mysql_gui_existing_env_skips_dialog(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "DataPilot.exe"), raising=False)
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")
    (tmp_path / ".env").write_text("MCP_CONFIG_HOST=127.0.0.1\n", encoding="utf-8")
    monkeypatch.setattr(
        first_run,
        "run_mysql_setup_dialog",
        lambda env_path: (_ for _ in ()).throw(AssertionError()),
    )

    assert first_run.ensure_gui_configuration() is True


def test_desktop_shortcut_targets_original_launcher_from_cache(monkeypatch, tmp_path):
    cached_exe = tmp_path / "cache" / "DataPilot.exe"
    original_exe = tmp_path / "original" / "DataPilot.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(cached_exe))
    monkeypatch.setenv("DATAPILOT_LAUNCHER_PATH", str(original_exe))
    monkeypatch.setenv("DATAPILOT_APP_BASE_DIR", str(original_exe.parent))
    captured = {}

    def fake_run(argv, **kwargs):
        captured["env"] = kwargs["env"]
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(first_run.subprocess, "run", fake_run)

    assert first_run.create_desktop_shortcut() is True
    assert captured["env"]["DATAPILOT_TARGET"] == str(original_exe)
    assert captured["env"]["DATAPILOT_WORKDIR"] == str(original_exe.parent)
