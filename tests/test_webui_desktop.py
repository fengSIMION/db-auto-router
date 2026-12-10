import inspect
import sys

from db_auto_router.webui.desktop import (
    JsBridge,
    choose_free_port,
    configure_webview,
    desktop_icon_path,
    desktop_window_geometry,
    desktop_window_options,
    desktop_loading_html,
    desktop_error_html,
    desktop_startup_splash_geometry,
    apply_window_icon,
    run_desktop,
    _create_startup_splash,
)


def test_choose_free_port_binds_loopback_only():
    sock, port = choose_free_port()
    try:
        assert sock.family.name == "AF_INET"
        assert sock.getsockname()[0] == "127.0.0.1"
        assert 1 <= port <= 65535
    finally:
        sock.close()


def test_js_bridge_returns_session_token():
    bridge = JsBridge("test-token")
    assert bridge.get_session_token() == "test-token"


def test_native_theme_colors_match_web_header():
    from db_auto_router.webui import desktop

    assert desktop._colorref("1E293B") == 0x003B291E
    dark = desktop._native_theme_colors(True)
    light = desktop._native_theme_colors(False)
    assert dark["caption"] == desktop._colorref("1E293B")
    assert dark["text"] == desktop._colorref("E5E7EB")
    assert dark["border"] == desktop._colorref("334155")
    assert light["caption"] == desktop._colorref("FFFFFF")
    assert light["text"] == desktop._colorref("1F2937")
    assert light["border"] == desktop._colorref("D8DEE9")


def test_apply_native_theme_sets_caption_text_border(monkeypatch):
    import ctypes
    from db_auto_router.webui import desktop

    calls = []

    def fake_set(hwnd, attr, ref, size):
        calls.append((hwnd, attr, ref._obj.value))
        return 0

    monkeypatch.setattr(ctypes.windll.dwmapi, "DwmSetWindowAttribute", fake_set)

    class Handle:
        def ToInt32(self):
            return 123

    handle = Handle()

    class Native:
        Handle = handle

    class Window:
        native = Native()

    assert desktop._apply_native_theme(Window(), True) is True
    assert [attr for _, attr, _ in calls] == [20, 35, 36, 34]
    assert calls[1][2] == desktop._colorref("1E293B")
    assert calls[2][2] == desktop._colorref("E5E7EB")


def test_js_bridge_set_native_theme_delegates_to_dwm_helper(monkeypatch):
    from db_auto_router.webui import desktop

    calls = []
    monkeypatch.setattr(desktop, "_apply_native_theme", lambda window, dark: calls.append((window, dark)) or True)
    window = object()
    bridge = desktop.JsBridge("test-token", window)
    assert bridge.set_native_theme(True) is True
    assert calls == [(window, True)]


def test_read_theme_dark_reads_ui_theme_file(tmp_path, monkeypatch):
    from db_auto_router import runtime_paths
    from db_auto_router.webui import desktop

    monkeypatch.setattr(runtime_paths, "application_base_dir", lambda: tmp_path)
    assert desktop._read_theme_dark() is False
    (tmp_path / "ui-theme.json").write_text('{"dark": true}', encoding="utf-8")
    assert desktop._read_theme_dark() is True
    (tmp_path / "ui-theme.json").write_text('{"dark": false}', encoding="utf-8")
    assert desktop._read_theme_dark() is False


def test_js_bridge_toggles_native_window_fullscreen():
    class FakeWindow:
        def __init__(self):
            self.fullscreen = False
            self.toggle_calls = 0

        def toggle_fullscreen(self):
            self.toggle_calls += 1
            self.fullscreen = not self.fullscreen

    window = FakeWindow()
    bridge = JsBridge("test-token", window)

    assert bridge.enter_fullscreen() is True
    assert window.fullscreen is True
    assert bridge.enter_fullscreen() is True
    assert window.toggle_calls == 1
    assert bridge.exit_fullscreen() is True
    assert window.fullscreen is False
    assert bridge.exit_fullscreen() is True
    assert window.toggle_calls == 2


def test_js_bridge_fullscreen_without_window_returns_false():
    bridge = JsBridge("test-token")
    assert bridge.enter_fullscreen() is False
    assert bridge.exit_fullscreen() is False


def test_js_bridge_keeps_preexisting_fullscreen_window():
    class FakeWindow:
        def __init__(self):
            self.fullscreen = True
            self.toggle_calls = 0

        def toggle_fullscreen(self):
            self.toggle_calls += 1
            self.fullscreen = not self.fullscreen

    window = FakeWindow()
    bridge = JsBridge("test-token", window)

    assert bridge.enter_fullscreen() is True
    assert bridge.exit_fullscreen() is True
    assert window.fullscreen is True
    assert window.toggle_calls == 0


def test_desktop_window_options_enable_startup_maximized():
    options = desktop_window_options((0, 0, 1280, 752))
    assert options["maximized"] is True
    assert options.get("fullscreen", False) is False
    assert options["width"] == 1152
    assert options["height"] == 676
    assert options["x"] == 64
    assert options["y"] == 38


def test_desktop_hidden_html_does_not_render_second_splash():
    html = desktop_loading_html()
    assert "正在初始化" not in html
    assert "初始化完成" not in html
    assert "card" not in html
    assert "@keyframes" not in html
    assert "http://" not in html
    assert "https://" not in html


def test_desktop_error_html_escapes_message():
    html = desktop_error_html("启动失败 <script>alert(1)</script>")
    assert "启动失败" in html
    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_desktop_startup_splash_is_centered_in_workarea():
    assert desktop_startup_splash_geometry((0, 0, 1280, 752)) == (380, 266, 520, 220)
    assert desktop_startup_splash_geometry((100, 50, 1920, 1080)) == (800, 480, 520, 220)


def test_run_desktop_does_not_create_a_second_startup_splash():
    source = inspect.getsource(run_desktop)
    assert "start_startup_splash(" not in source


def test_native_startup_splash_uses_flicker_free_painting():
    source = inspect.getsource(_create_startup_splash)
    assert "CreateCompatibleDC" in source
    assert "CreateCompatibleBitmap" in source
    assert "BitBlt" in source
    assert "WM_ERASEBKGND" in source
    assert "0x10000000" not in source
    assert "ShowWindow" in source
    assert "RedrawWindow" in source
    assert source.index("user32.RedrawWindow(hwnd") < source.index("user32.ShowWindow(hwnd")


def test_native_startup_splash_can_be_created_and_destroyed():
    if sys.platform != "win32":
        return
    splash = _create_startup_splash((0, 0, 1280, 752))
    assert splash is not None
    try:
        import ctypes
        assert ctypes.windll.user32.IsWindowVisible(splash.hwnd)
    finally:
        splash.close()


def test_configure_webview_disables_external_browser_links():
    class FakeWebview:
        def __init__(self):
            self.settings = {"OPEN_EXTERNAL_LINKS_IN_BROWSER": True}

    webview = FakeWebview()
    configure_webview(webview)
    assert webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] is False


def test_desktop_icon_path_points_to_app_icon():
    icon = desktop_icon_path()
    assert icon.exists()
    assert icon.name == "mcp-app-icon.ico"
    assert icon.stat().st_size > 0


def test_apply_window_icon_sets_both_native_icon_sizes(monkeypatch):
    import ctypes
    from types import SimpleNamespace

    calls = []

    class FakeUser32:
        def LoadImageW(self, *args):
            calls.append(("load", args))
            return 123

        def SendMessageW(self, *args):
            calls.append(("send", args))
            return 0

    user32 = FakeUser32()
    user32.LoadImageW = lambda *args: (calls.append(("load", args)) or 123)
    user32.SendMessageW = lambda *args: (calls.append(("send", args)) or 0)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32))
    window = SimpleNamespace(native=SimpleNamespace(Handle=SimpleNamespace(ToInt32=lambda: 456)))
    icon = desktop_icon_path()

    apply_window_icon(window, icon)

    assert calls[0][0] == "load"
    assert calls[0][1][1] == str(icon)
    assert calls[1:] == [
        ("send", (456, 0x0080, 0, 123)),
        ("send", (456, 0x0080, 1, 123)),
    ]
    assert window._datapilot_hicon == 123


def test_window_geometry_fits_current_workarea():
    width, height, x, y, min_width, min_height = desktop_window_geometry((0, 0, 1280, 752))
    assert width == 1152
    assert height == 676
    assert x == 64
    assert y == 38
    assert min_width <= width
    assert min_height <= height
    assert x >= 0 and y >= 0
    assert x + width <= 1280
    assert y + height <= 752


def test_window_geometry_caps_on_large_screen():
    width, height, x, y, _min_width, _min_height = desktop_window_geometry((0, 0, 2560, 1440))
    assert width == 1280
    assert height == 800
    assert x == 640
    assert y == 320


def test_window_geometry_shrinks_on_small_screen():
    width, height, x, y, min_width, min_height = desktop_window_geometry((0, 0, 1024, 600))
    assert width == 921
    assert height == 540
    assert x == 51
    assert y == 30
    assert min_width <= width
    assert min_height <= height
