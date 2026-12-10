import sys
from pathlib import Path

import pytest

from db_auto_router import runtime_paths


def _frozen_macos(monkeypatch, tmp_path):
    """把当前进程伪装成"macOS 上冻结运行的 DataPilot.app"。"""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        sys, "executable",
        str(tmp_path / "DataPilot.app" / "Contents" / "MacOS" / "DataPilot"),
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.delenv("DATAPILOT_APP_BASE_DIR", raising=False)


def test_application_base_dir_uses_application_support_on_macos(monkeypatch, tmp_path):
    _frozen_macos(monkeypatch, tmp_path)

    base = runtime_paths.application_base_dir()

    assert base == tmp_path / "home" / "Library" / "Application Support" / "DataPilot"
    assert base.is_dir()


def test_application_base_dir_override_still_wins_on_macos(monkeypatch, tmp_path):
    _frozen_macos(monkeypatch, tmp_path)
    monkeypatch.setenv("DATAPILOT_APP_BASE_DIR", str(tmp_path / "custom"))

    assert runtime_paths.application_base_dir() == (tmp_path / "custom").resolve()


def test_webview_gui_uses_edgechromium_only_on_windows(monkeypatch):
    from db_auto_router.webui import desktop

    monkeypatch.setattr(sys, "platform", "win32")
    assert desktop._webview_gui() == "edgechromium"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert desktop._webview_gui() is None


def test_single_instance_module_is_importable_off_windows(monkeypatch):
    import importlib

    from tools import windows_single_instance

    monkeypatch.setattr(sys, "platform", "darwin")
    module = importlib.reload(windows_single_instance)
    try:
        assert module.wintypes is None
        assert module.claim_or_restore_webui() is True
    finally:
        monkeypatch.undo()
        importlib.reload(windows_single_instance)
