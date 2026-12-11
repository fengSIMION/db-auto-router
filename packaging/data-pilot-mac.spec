# -*- coding: utf-8 -*-
"""PyInstaller spec for the macOS DataPilot.app bundle (onedir, no cache launcher)."""
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

if sys.platform != "darwin":
    raise SystemExit("data-pilot-mac.spec 只能在 macOS 上执行")

ROOT = Path(SPECPATH).parent

# 应用版本号与 db_auto_router/config.py 的 MCP_SERVER_INFO 同源，避免包内版本与发布版本不一致
_version_source = (ROOT / "db_auto_router" / "config.py").read_text(encoding="utf-8")
APP_VERSION = re.search(
    r'MCP_SERVER_INFO\s*=\s*\{[^}]*"version"\s*:\s*"([^"]+)"', _version_source, re.S
).group(1)

datas = [
    (str(ROOT / "db_auto_router" / "webui" / "static"), "db_auto_router/webui/static"),
    (str(ROOT / "packaging" / "profiles" / "sqlite" / "datapilot-build-profile.json"), "."),
] + collect_data_files("webview")

hiddenimports = (
    collect_submodules("db_auto_router")
    + collect_submodules("mysql.connector.plugins")
    + collect_submodules("mysql.connector.locales")
    + collect_submodules("sqlglot.dialects")
    + [
        "tools.webui_app",
        "tools.windows_single_instance",
        "uvicorn",
        "fastapi",
        "starlette",
        "pydantic",
        "mcp",
        "mcp_types",
        "sqlglot",
        "dotenv",
        "tkinter",
        "mysql.connector",
        "psycopg2",
        "oracledb",
        "webview",
        "webview.platforms.cocoa",
    ]
)

excludes = [
    "numpy",
    "numpy.*",
    "PIL",
    "PIL.*",
    "setuptools",
    "setuptools.*",
    "pkg_resources",
    "pkg_resources.*",
    "pytest",
    "pytest.*",
    "_pytest",
    "_pytest.*",
    "_mysql_connector",
]

icon_path = ROOT / "packaging" / "build" / "mac-icon" / "DataPilot.icns"

a = Analysis(
    [str(ROOT / "tools" / "datapilot_app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=2,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DataPilot",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_path) if icon_path.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="DataPilot",
)

app = BUNDLE(
    coll,
    name="DataPilot.app",
    bundle_identifier="com.datapilot.console",
    info_plist={
        "CFBundleDisplayName": "DataPilot",
        "CFBundleShortVersionString": APP_VERSION,
        "CFBundleVersion": APP_VERSION,
        "NSHighResolutionCapable": True,
    },
)
