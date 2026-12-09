# -*- coding: utf-8 -*-
"""DataPilot unified entry point and packaging regression tests."""
import sys
from pathlib import Path
from types import SimpleNamespace

import tools.datapilot_app as app


def test_gui_mode_claims_instance_before_first_run(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe"])
    monkeypatch.setattr(
        "tools.windows_single_instance.claim_or_restore_webui",
        lambda: calls.append("claim") or True,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.ensure_gui_configuration",
        lambda: calls.append("configure") or True,
    )

    def webui_main(claim_instance=True):
        calls.append(("gui", claim_instance))

    monkeypatch.setitem(
        sys.modules,
        "tools.webui_app",
        SimpleNamespace(main=webui_main),
    )

    app.main()

    assert calls == ["claim", "configure", ("gui", False)]


def test_frozen_gui_starts_splash_before_first_run(monkeypatch):
    calls = []
    splash_session = ("thread", {"splash": object()})
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe"])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        "tools.windows_single_instance.claim_or_restore_webui",
        lambda: calls.append("claim") or True,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.needs_gui_initialization",
        lambda: calls.append("needs-init") or True,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.desktop.start_startup_splash",
        lambda: calls.append("splash") or splash_session,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.desktop.close_startup_splash",
        lambda session: calls.append(("close-splash", session)),
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.ensure_gui_configuration",
        lambda: calls.append("configure") or True,
    )

    def webui_main(claim_instance=True, startup_splash=None):
        calls.append(("gui", claim_instance, startup_splash))

    monkeypatch.setitem(
        sys.modules,
        "tools.webui_app",
        SimpleNamespace(main=webui_main),
    )

    app.main()

    assert calls == ["claim", "needs-init", "splash", "configure", ("gui", False, splash_session)]


def test_frozen_gui_skips_splash_after_initialization(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe"])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        "tools.windows_single_instance.claim_or_restore_webui",
        lambda: calls.append("claim") or True,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.needs_gui_initialization",
        lambda: calls.append("needs-init") or False,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.desktop.start_startup_splash",
        lambda: calls.append("splash") or ("thread", {}),
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.ensure_gui_configuration",
        lambda: calls.append("configure") or True,
    )

    def webui_main(claim_instance=True, startup_splash=None):
        calls.append(("gui", claim_instance, startup_splash))

    monkeypatch.setitem(
        sys.modules,
        "tools.webui_app",
        SimpleNamespace(main=webui_main),
    )

    app.main()

    assert calls == ["claim", "needs-init", "configure", ("gui", False, None)]


def test_gui_existing_instance_skips_first_run(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe"])
    monkeypatch.setattr(
        "tools.windows_single_instance.claim_or_restore_webui",
        lambda: calls.append("claim") or False,
    )
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.ensure_gui_configuration",
        lambda: calls.append("configure") or True,
    )
    monkeypatch.setitem(
        sys.modules,
        "tools.webui_app",
        SimpleNamespace(main=lambda **kwargs: calls.append("gui")),
    )

    app.main()

    assert calls == ["claim"]


def test_mcp_mode_restores_stdio_and_dispatches_to_server(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe", "--mcp"])
    monkeypatch.setattr(app, "_ensure_windows_stdio", lambda: calls.append("stdio"))
    monkeypatch.setitem(
        sys.modules,
        "db_auto_router.server",
        SimpleNamespace(main=lambda: calls.append("mcp")),
    )

    app.main()

    assert calls == ["stdio", "mcp"]


def test_webui_service_mode_restores_stdio_and_starts_headless_host(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "argv", ["DataPilot.exe", "--webui-service"])
    monkeypatch.setattr(app, "_ensure_windows_stdio", lambda: calls.append("stdio"))
    monkeypatch.setattr(
        "db_auto_router.webui.first_run.ensure_gui_configuration",
        lambda: calls.append("configure") or True,
    )
    monkeypatch.setitem(
        sys.modules,
        "db_auto_router.webui.service_host",
        SimpleNamespace(main=lambda: calls.append("service")),
    )

    app.main()

    assert calls == ["stdio", "configure", "service"]


def test_pyinstaller_spec_excludes_local_runtime_data():
    root = Path(__file__).resolve().parents[1]
    spec = (root / "packaging" / "data-pilot.spec").read_text(encoding="utf-8")

    assert "db_auto_router" in spec
    assert "webui" in spec
    assert "mcp-app-icon.ico" in spec
    assert "DATAPILOT_BUILD_MODE" in spec
    assert "datapilot-build-profile.json" in spec
    assert "mysql-client" in spec
    assert "pg-client" in spec
    assert "collect_submodules(\"mysql.connector.plugins\")" in spec
    assert "collect_submodules(\"mysql.connector.locales\")" in spec
    assert "vendor" in spec
    for module in ("numpy", "PIL", "setuptools", "pytest", "_pytest", "_mysql_connector"):
        assert f'"{module}"' in spec
    assert "optimize=2" in spec
    assert "DATAPILOT_BUILD_LAYOUT" in spec
    assert "exclude_binaries=True" in spec
    assert "COLLECT(" in spec
    assert 'excludes += ["webview", "webview.*"]' in spec
    for forbidden in ('"data"', "'data'", '"logs"', "'logs'", '".env"', "'.env'"):
        assert forbidden not in spec


def test_build_script_creates_mode_version_directories():
    root = Path(__file__).resolve().parents[1]
    script = (root / "packaging" / "build_exe.ps1").read_text(encoding="utf-8")

    assert "MCP_SERVER_INFO" in script
    assert "SQLite" in script
    assert "MySQL" in script
    assert "DATAPILOT_BUILD_MODE" in script
    assert "mysqldump.exe" in script
    assert "mysql-client" in script
    assert "pg_dump.exe" in script
    assert "pg-client" in script
    assert "packaging\\dist" in script
    assert "while (Test-Path $distDir)" in script
    assert "DataPilot.exe" in script


def test_bat_entry_is_ascii_with_crlf():
    root = Path(__file__).resolve().parents[1]
    data = (root / "packaging" / "build_exe.bat").read_bytes()

    assert all(byte < 128 for byte in data)
    assert b"\r\n" in data
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert b"powershell" in data.lower()
    assert b"build_exe.ps1" in data


def test_cached_build_script_creates_single_launcher():
    root = Path(__file__).resolve().parents[1]
    script = (root / "packaging" / "build_cached_exe.ps1").read_text(encoding="utf-8")
    launcher = (root / "packaging" / "cache_launcher.cs").read_text(encoding="utf-8")

    assert "DATAPILOT_BUILD_LAYOUT" in script
    assert "onedir" in script
    assert "build_cached_package.py" in script
    assert "while (Test-Path $distDir)" in script
    assert "DataPilot.exe" in script
    assert "DataPilotCache.payload.zip" in launcher
    assert "DATAPILOT_APP_BASE_DIR" in launcher
    assert "DATAPILOT_LAUNCHER_PATH" in launcher
    assert "ZipArchive" in launcher
    assert "Path.GetFullPath" in launcher
    assert "Mutex" in launcher
    assert "CreateProcessW" in launcher
    assert "STARTF_USESTDHANDLES" in launcher
    assert "--webui-service" in launcher
    assert "NativeWebViewHost" in launcher
    assert "DataPilotCache.webview2.core.dll" in launcher
    assert "ClaimGuiInstance" in launcher
    assert '".tmp-" + Guid.NewGuid().ToString("N")' in launcher
    assert '".tmp-" + key' not in launcher
    assert "CleanupOldCaches(cacheRoot, key)" in launcher
    assert '".garbage-" + Guid.NewGuid().ToString("N")' in launcher
    assert "Directory.Move(dir, garbage)" in launcher
    assert "IsLowerHex" in launcher
    assert "HandleExistingInstance" in launcher
    assert "QueryFullProcessImageNameW" in launcher
    assert "MessageBoxW" in launcher
    assert "MB_YESNO" in launcher
    assert "WM_CLOSE" in launcher


def test_cached_bat_entry_is_ascii_with_crlf():
    root = Path(__file__).resolve().parents[1]
    data = (root / "packaging" / "build_cached_exe.bat").read_bytes()

    assert all(byte < 128 for byte in data)
    assert b"\r\n" in data
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert b"build_cached_exe.ps1" in data
