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


def test_get_driver_dm_on_macos_explains_unsupported_platform(monkeypatch):
    from db_auto_router import drivers

    real_import_module = drivers.importlib.import_module

    def fake_import_module(name):
        if name == "dmPython":
            raise ImportError("No module named 'dmPython'")
        return real_import_module(name)

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(drivers.importlib, "import_module", fake_import_module)
    drivers._cache.pop("dmPython", None)
    try:
        with pytest.raises(ImportError) as excinfo:
            drivers.get_driver("dm")
    finally:
        drivers._cache.pop("dmPython", None)

    message = str(excinfo.value)
    assert "macOS 暂不支持达梦" in message
    assert "pip install" not in message


def test_mcp_configuration_error_names_the_app_per_platform(monkeypatch, tmp_path):
    from db_auto_router.webui import first_run

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(first_run, "get_build_mode", lambda: "mysql")
    monkeypatch.setattr(first_run, "_env_path", lambda: tmp_path / "missing.env")

    assert "DataPilot.app" in first_run.mcp_configuration_error()


def test_dump_cli_missing_hint_matches_platform(monkeypatch):
    from db_auto_router import dump

    monkeypatch.setattr(sys, "platform", "darwin")
    assert "brew install mysql-client" in dump._cli_missing_hint("mysqldump")
    assert "brew install libpq" in dump._cli_missing_hint("pg_dump")

    monkeypatch.setattr(sys, "platform", "win32")
    assert "mysqldump.exe 在 PATH" in dump._cli_missing_hint("mysqldump")
    assert "pg_dump.exe 在 PATH" in dump._cli_missing_hint("pg_dump")


def test_mac_build_assets_exclude_windows_only_parts():
    root = Path(__file__).resolve().parents[1]

    spec = (root / "packaging" / "data-pilot-mac.spec").read_text(encoding="utf-8")
    assert "cache_launcher" not in spec
    assert "vendor" not in spec
    assert "dmPython" not in spec
    assert 'bundle_identifier="com.datapilot.console"' in spec
    assert "webview.platforms.cocoa" in spec
    # 应用版本号必须读取项目版本，不能在 spec 里写死
    assert "MCP_SERVER_INFO" in spec
    assert "5.1.0" not in spec


def test_mac_build_script_covers_build_sign_smoke_and_zip():
    root = Path(__file__).resolve().parents[1]

    script = (root / "packaging" / "build_mac_app.sh").read_text(encoding="utf-8")
    assert "data-pilot-mac.spec" in script
    assert "codesign" in script
    assert "initialize" in script
    assert "ditto" in script


def test_mac_workflow_runs_build_script_and_uploads_artifact():
    root = Path(__file__).resolve().parents[1]

    workflow = (root / ".github" / "workflows" / "build-mac.yml").read_text(encoding="utf-8")
    assert "packaging/build_mac_app.sh" in workflow
    assert "actions/upload-artifact" in workflow
    assert "workflow_dispatch" in workflow

    attributes = (root / ".gitattributes").read_text(encoding="utf-8")
    assert "packaging/*.sh text eol=lf" in attributes
