# -*- coding: utf-8 -*-
"""PyInstaller spec for DataPilot single-file and cached-directory builds."""
import os
import sysconfig
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
BUILD_MODE = os.environ.get("DATAPILOT_BUILD_MODE", "sqlite").strip().lower()
BUILD_LAYOUT = os.environ.get("DATAPILOT_BUILD_LAYOUT", "onefile").strip().lower()
if BUILD_MODE not in ("sqlite", "mysql"):
    raise SystemExit(f"Unsupported DATAPILOT_BUILD_MODE: {BUILD_MODE}")
if BUILD_LAYOUT not in ("onefile", "onedir"):
    raise SystemExit(f"Unsupported DATAPILOT_BUILD_LAYOUT: {BUILD_LAYOUT}")

profile_path = ROOT / "packaging" / "profiles" / BUILD_MODE / "datapilot-build-profile.json"

datas = [
    (str(ROOT / "db_auto_router" / "webui" / "static"), "db_auto_router/webui/static"),
    (str(ROOT / "tools" / "mcp-app-icon.ico"), "tools"),
    (str(ROOT / "packaging" / "vendor" / "mysql-client"), "mysql-client"),
    (str(ROOT / "packaging" / "vendor" / "pg-client"), "pg-client"),
    (str(profile_path), "."),
]
if BUILD_LAYOUT == "onefile":
    datas += collect_data_files("webview")

hiddenimports = collect_submodules("db_auto_router") + collect_submodules("mysql.connector.plugins") + collect_submodules("mysql.connector.locales") + [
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
    "clr",
    "pythonnet",
    "mysql.connector",
    "dmPython",
    "psycopg2",
    "oracledb",
    "dmdpi",
] + collect_submodules("sqlglot.dialects")

# dmPython 的运行时依赖：pip 包通过 dmPython.pth 在解释器启动时执行 import dmdpi，
# 由 dmdpi 把 site-packages/dpi 加入 DLL 搜索路径。PyInstaller 冻结后 .pth 不生效，
# 必须显式收集 dpi 目录的 DLL，并在导入 dmPython 前手动执行 dmdpi（见 drivers.py）。
_dpi_dir = Path(sysconfig.get_paths()["purelib"]) / "dpi"
dm_binaries = [(str(p), "dpi") for p in _dpi_dir.glob("*.dll")] if _dpi_dir.is_dir() else []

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
if BUILD_LAYOUT == "onedir":
    excludes += ["webview", "webview.*"]

a = Analysis(
    [str(ROOT / "tools" / "datapilot_app.py")],
    pathex=[str(ROOT)],
    binaries=dm_binaries,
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

if BUILD_LAYOUT == "onedir":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="DataPilot",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ROOT / "tools" / "mcp-app-icon.ico"),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        name="DataPilot",
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="DataPilot",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ROOT / "tools" / "mcp-app-icon.ico"),
    )
