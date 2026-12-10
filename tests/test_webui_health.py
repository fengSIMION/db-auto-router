# -*- coding: utf-8 -*-
"""Datasource health dashboard UI tests."""
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

STATIC_DIR = Path(__file__).resolve().parents[1] / "db_auto_router" / "webui" / "static"


def _serve_static():
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(STATIC_DIR.parent))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_health_summary_status_dot_and_test_all():
    server, thread = _serve_static()
    rows = [
        {"dir": "*", "name": "Healthy", "code": "healthy", "type": "mysql", "url": "10.0.0.1:3306", "user": "root", "schema": "", "default": 1, "confirm": 1, "has_password": True,
         "health": {"status": "up", "latency_ms": 12, "server_version": "MySQL 8.0", "last_error": ""},
         "pool": {"idle": 1, "in_use": 0, "total": 1}},
        {"dir": "*", "name": "Broken", "code": "broken", "type": "postgres", "url": "10.0.0.2:5432", "user": "u", "schema": "", "default": 0, "confirm": 1, "has_password": True,
         "health": {"status": "down", "latency_ms": 3, "server_version": "", "last_error": "connection refused"},
         "pool": {"idle": 0, "in_use": 0, "total": 0}},
        {"dir": "*", "name": "Unknown", "code": "unknown", "type": "dm", "url": "10.0.0.3:5236", "user": "u", "schema": "", "default": 0, "confirm": 1, "has_password": False,
         "health": {}, "pool": {"idle": 0, "in_use": 0, "total": 0}},
    ]

    def mock_api(route):
        path = route.request.url
        if path.endswith("/api/backend"):
            payload = {"ok": True, "data": {
                "kind": "sqlite", "desc": "SQLite test", "desc_short": "SQLite test",
                "fingerprint": 1, "fingerprint_text": "test", "can_refresh": False,
                "has_write_confirm": True, "pool": {"idle": 1, "in_use": 0, "total": 1, "max_size": 10},
            }}
        elif path.endswith("/api/datasources/test-all"):
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        elif path.endswith("/api/datasources"):
            payload = {"ok": True, "data": rows, "meta": {"total_rows": len(rows)}}
        else:
            payload = {"ok": True, "data": [], "meta": {"total_rows": 0}}
        route.fulfill(json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.route("**/api/**", mock_api)
            page.add_init_script("window.DATAPILOT_TOKEN = 'test-token';")
            page.goto(f"http://127.0.0.1:{server.server_port}/static/index.html")
            page.wait_for_function("document.querySelectorAll('#datasource-table tbody tr').length === 3")

            summary = page.locator("#health-summary").inner_text()
            assert "正常 1" in summary
            assert "异常 1" in summary
            assert "未测试 1" in summary
            assert "连接池 1/10" in summary

            up_title = page.locator(".health-dot.up").get_attribute("title")
            assert "MySQL 8.0" in up_title
            assert "12 ms" in up_title
            down_title = page.locator(".health-dot.down").get_attribute("title")
            assert "connection refused" in down_title
            assert page.locator(".health-dot.unknown").count() == 1

            page.locator("#test-all").click()
            page.wait_for_timeout(200)
            assert page.locator("#test-all").is_enabled()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
