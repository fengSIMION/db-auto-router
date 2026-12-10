# -*- coding: utf-8 -*-
"""Build profile and first-run configuration tests."""
import json
import sys
from pathlib import Path

from db_auto_router import build_profile
from db_auto_router.webui import bootstrap


def test_load_build_profile_from_bundled_resource(monkeypatch, tmp_path):
    (tmp_path / "datapilot-build-profile.json").write_text(
        json.dumps({"mode": "mysql", "version": "5.0.0"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert build_profile.load_build_profile() == {"mode": "mysql", "version": "5.0.0"}


def test_source_mode_has_no_build_profile(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert build_profile.load_build_profile() is None


def test_external_env_wins_over_embedded_build_mode(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("MCP_CONFIG_MODE=sqlite\n", encoding="utf-8")
    monkeypatch.delenv("MCP_CONFIG_MODE", raising=False)
    monkeypatch.setattr(bootstrap, "load_build_profile", lambda: {"mode": "mysql"})

    assert bootstrap.load_project_env(tmp_path) is True
    assert bootstrap.get_build_mode() == "sqlite"


def test_embedded_mode_applies_when_external_env_has_no_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("MCP_CONFIG_MODE", raising=False)
    monkeypatch.setattr(bootstrap, "load_build_profile", lambda: {"mode": "mysql"})

    assert bootstrap.load_project_env(tmp_path) is False
    assert bootstrap.get_build_mode() == "mysql"
