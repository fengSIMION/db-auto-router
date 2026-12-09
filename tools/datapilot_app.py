# -*- coding: utf-8 -*-
"""DataPilot single-binary entry point.

No arguments (or GUI flags): launch the desktop datasource console.
--mcp: run the MCP server over stdio for Claude Code / StepCode / Cursor.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db_auto_router.webui.bootstrap import load_project_env

load_project_env()


def _ensure_windows_stdio():
    """Restore pipes for a windowed PyInstaller EXE running in MCP mode."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        import msvcrt

        kernel32 = ctypes.windll.kernel32
        kernel32.GetStdHandle.argtypes = [ctypes.c_ulong]
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        streams = (
            ("stdin", -10, os.O_RDONLY, "r"),
            ("stdout", -11, os.O_WRONLY, "w"),
            ("stderr", -12, os.O_WRONLY, "w"),
        )
        for name, std_handle, access, mode in streams:
            if getattr(sys, name) is not None:
                continue
            handle = kernel32.GetStdHandle(std_handle)
            if not handle or handle == ctypes.c_void_p(-1).value:
                continue
            fd = msvcrt.open_osfhandle(handle, access)
            stream = os.fdopen(
                fd,
                mode,
                encoding="utf-8",
                errors="replace",
                buffering=1,
                closefd=False,
            )
            setattr(sys, name, stream)
    except Exception:
        pass


def main():
    if "--mcp" in sys.argv[1:]:
        _ensure_windows_stdio()
        from db_auto_router.webui.first_run import mcp_configuration_error

        error = mcp_configuration_error()
        if error:
            print(error, file=sys.stderr)
            raise SystemExit(2)
        from db_auto_router.server import main as mcp_main

        mcp_main()
        return

    if "--webui-service" in sys.argv[1:]:
        _ensure_windows_stdio()
        from db_auto_router.webui.first_run import ensure_gui_configuration

        if not ensure_gui_configuration():
            raise SystemExit(2)
        from db_auto_router.webui.service_host import main as service_main

        service_main()
        return

    from tools.windows_single_instance import claim_or_restore_webui

    if not claim_or_restore_webui():
        return

    startup_splash = None
    if getattr(sys, "frozen", False):
        from db_auto_router.webui.desktop import start_startup_splash, close_startup_splash
        from db_auto_router.webui.first_run import needs_gui_initialization

        if needs_gui_initialization():
            startup_splash = start_startup_splash()

    try:
        from db_auto_router.webui.first_run import ensure_gui_configuration

        if not ensure_gui_configuration():
            if startup_splash:
                close_startup_splash(startup_splash)
            return
        from tools.webui_app import main as webui_main

        if startup_splash:
            webui_main(claim_instance=False, startup_splash=startup_splash)
        else:
            webui_main(claim_instance=False)
    except Exception:
        if startup_splash:
            close_startup_splash(startup_splash)
        raise


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    main()
