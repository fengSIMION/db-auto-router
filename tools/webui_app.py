# -*- coding: utf-8 -*-
"""DataPilot desktop entry point."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db_auto_router.webui.bootstrap import load_project_env

load_project_env()


def _confirm(message: str, title: str = "DataPilot") -> bool:
    from tkinter import Tk, messagebox

    root = Tk()
    root.withdraw()
    try:
        return bool(messagebox.askyesno(title, message, parent=root))
    finally:
        root.destroy()


def main(claim_instance=True, startup_splash=None):
    parser = argparse.ArgumentParser(description="DataPilot Web UI")
    parser.add_argument("--backend", choices=("sqlite", "mysql"), default=None)
    parser.add_argument("--desktop", action="store_true", help="强制使用桌面窗口")
    parser.add_argument("--legacy", action="store_true", help="启动旧版 Tk GUI")
    args, unknown = parser.parse_known_args()
    if unknown:
        parser.error("unrecognized arguments: %s" % " ".join(unknown))

    if args.legacy:
        if startup_splash:
            from db_auto_router.webui.desktop import close_startup_splash
            close_startup_splash(startup_splash)
        from tools.manage_datasources_gui import main as legacy_main
        legacy_main()
        return

    backend = None
    if args.backend:
        from db_auto_router import config as cfg
        from db_auto_router.configbackend import get_backend

        backend, mismatch = get_backend(args.backend)
        if mismatch:
            go_on = _confirm(
                f"当前 .env 为 MCP_CONFIG_MODE={cfg.CFG_MODE}，MCP 读取的是 {cfg.CFG_MODE} 配置库；"
                f"本次强制编辑 {backend.kind}，改动不会在 MCP 生效。\n\n仍要继续吗？",
                "模式提醒",
            )
            if not go_on:
                if startup_splash:
                    from db_auto_router.webui.desktop import close_startup_splash
                    close_startup_splash(startup_splash)
                return

    from db_auto_router.webui.desktop import run_desktop

    try:
        run_desktop(backend=backend, claim_instance=claim_instance, startup_splash=startup_splash)
    except Exception as exc:
        go_legacy = _confirm(
            f"Web UI 启动失败：{type(exc).__name__}: {exc}\n\n是否启动旧版 Tk GUI？",
            "DataPilot",
        )
        if go_legacy:
            from tools.manage_datasources_gui import main as legacy_main
            legacy_main()


if __name__ == "__main__":
    main()
