# -*- coding: utf-8 -*-
"""Headless local API host used by the native WebView2 desktop shell."""
from __future__ import annotations

import json
import secrets
import sys
import threading


def main() -> None:
    import uvicorn

    from db_auto_router.configbackend import get_backend
    from db_auto_router.webui.desktop import _wait_until_ready, choose_free_port
    from db_auto_router.webui.server import build_app

    sock, port = choose_free_port()
    token = secrets.token_urlsafe(32)
    app = build_app(backend=get_backend()[0], token=token)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(
        target=server.run,
        kwargs={"sockets": [sock]},
        daemon=True,
    )
    thread.start()
    if not _wait_until_ready(port, timeout=15):
        server.should_exit = True
        sock.close()
        raise RuntimeError("本地 Web UI 服务启动超时")

    print(json.dumps({"event": "ready", "port": port, "token": token}), flush=True)
    try:
        thread.join()
    finally:
        server.should_exit = True
        sock.close()
