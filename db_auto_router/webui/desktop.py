# -*- coding: utf-8 -*-
"""pywebview desktop shell for the DataPilot local Web UI."""
from __future__ import annotations

import ctypes
import secrets
import socket
import sys
import threading
import time
from html import escape

from db_auto_router.runtime_paths import resource_dir
from tools.windows_single_instance import claim_or_restore_webui


def choose_free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    return sock, sock.getsockname()[1]


class JsBridge:
    def __init__(self, token: str, window=None):
        self._token = token
        self._window = window
        self._fullscreen = bool(getattr(window, "fullscreen", False))
        self._owns_fullscreen = False

    def bind_window(self, window):
        self._window = window
        self._fullscreen = bool(getattr(window, "fullscreen", False))
        self._owns_fullscreen = False

    def get_session_token(self):
        return self._token

    def _set_fullscreen(self, enabled: bool):
        if self._window is None:
            return False
        if enabled:
            if not self._fullscreen:
                self._window.toggle_fullscreen()
                self._fullscreen = True
                self._owns_fullscreen = True
        elif self._owns_fullscreen:
            if self._fullscreen:
                self._window.toggle_fullscreen()
                self._fullscreen = False
            self._owns_fullscreen = False
        return True

    def enter_fullscreen(self):
        return self._set_fullscreen(True)

    def exit_fullscreen(self):
        return self._set_fullscreen(False)

    def set_native_theme(self, dark: bool):
        return _apply_native_theme(self._window, bool(dark))


def _wait_until_ready(port: int, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def _webview_gui():
    """pywebview 渲染后端：Windows 用 EdgeChromium（WebView2）；macOS 交给 pywebview 自动选择（Cocoa/WebKit）。"""
    if sys.platform == "win32":
        return "edgechromium"
    return None


def _target_work_area():
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                        ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        user32 = ctypes.windll.user32
        point = POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return None
        monitor = user32.MonitorFromPoint(point, 2)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        work = info.rcWork
        return work.left, work.top, work.right - work.left, work.bottom - work.top
    except Exception:
        return None


def desktop_window_geometry(area):
    left, top, area_width, area_height = area or (0, 0, 1280, 800)
    width = max(1, min(1280, int(area_width * 0.9)))
    height = max(1, min(800, int(area_height * 0.9)))
    x = left + max(0, (area_width - width) // 2)
    y = top + max(0, (area_height - height) // 2)
    min_width = min(900, width)
    min_height = min(600, height)
    return width, height, x, y, min_width, min_height


def desktop_window_options(area):
    width, height, x, y, min_width, min_height = desktop_window_geometry(area)
    return {
        "width": width,
        "height": height,
        "x": x,
        "y": y,
        "min_size": (min_width, min_height),
        "maximized": True,
        "fullscreen": False,
    }


def desktop_startup_splash_geometry(area):
    left, top, area_width, area_height = area or (0, 0, 1280, 800)
    width, height = 520, 220
    x = left + max(0, (area_width - width) // 2)
    y = top + max(0, (area_height - height) // 2)
    return x, y, width, height


_SPLASH_CLASS_NAME = "DataPilotStartupSplash"
_SPLASH_CLASS_ATOM = None
_SPLASH_WNDPROC = None
_SPLASH_STATE = {"status": "正在初始化…", "complete": False, "frame": 0}


class _StartupSplash:
    def __init__(self, hwnd):
        self.hwnd = hwnd

    def set_status(self, text: str):
        _SPLASH_STATE["status"] = text or ""
        if self.hwnd:
            user32 = ctypes.windll.user32
            user32.InvalidateRect(self.hwnd, None, False)
            user32.UpdateWindow(self.hwnd)

    def complete(self):
        _SPLASH_STATE["status"] = "初始化完成"
        _SPLASH_STATE["complete"] = True
        if self.hwnd:
            user32 = ctypes.windll.user32
            user32.InvalidateRect(self.hwnd, None, False)
            user32.UpdateWindow(self.hwnd)

    def close(self):
        if self.hwnd:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.SendMessageW.restype = ctypes.c_ssize_t
            user32.SendMessageW(self.hwnd, 0x0010, 0, 0)

    def destroy(self):
        if self.hwnd:
            ctypes.windll.user32.DestroyWindow(self.hwnd)
            self.hwnd = None


def _create_startup_splash(area):
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        global _SPLASH_CLASS_ATOM, _SPLASH_WNDPROC

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        kernel32 = ctypes.windll.kernel32
        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
            wintypes.WPARAM, wintypes.LPARAM,
        )

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class PAINTSTRUCT(ctypes.Structure):
            _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL),
                        ("rcPaint", RECT), ("fRestore", wintypes.BOOL),
                        ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
            ]

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        user32.RegisterClassW.restype = ctypes.c_ushort
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
        user32.LoadCursorW.restype = wintypes.HANDLE
        user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.BeginPaint.restype = wintypes.HDC
        user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.EndPaint.restype = wintypes.BOOL
        user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
        user32.GetClientRect.restype = wintypes.BOOL
        user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), wintypes.HBRUSH]
        user32.FillRect.restype = ctypes.c_int
        user32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(RECT), wintypes.UINT]
        user32.DrawTextW.restype = ctypes.c_int
        user32.UpdateWindow.argtypes = [wintypes.HWND]
        user32.UpdateWindow.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.RedrawWindow.argtypes = [
            wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
        ]
        user32.RedrawWindow.restype = wintypes.BOOL
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.PostMessageW.restype = wintypes.BOOL
        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        user32.PostQuitMessage.restype = None
        user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
        user32.SetTimer.restype = ctypes.c_size_t
        user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
        user32.KillTimer.restype = wintypes.BOOL
        user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        user32.InvalidateRect.restype = wintypes.BOOL
        gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
        gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteObject.restype = wintypes.BOOL
        gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
        gdi32.SetBkMode.restype = ctypes.c_int
        gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
        gdi32.SetTextColor.restype = wintypes.COLORREF
        gdi32.CreateFontW.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
            wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPCWSTR,
        ]
        gdi32.CreateFontW.restype = wintypes.HFONT
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.GetStockObject.argtypes = [ctypes.c_int]
        gdi32.GetStockObject.restype = wintypes.HGDIOBJ
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.BitBlt.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
        ]
        gdi32.BitBlt.restype = wintypes.BOOL
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.DeleteDC.restype = wintypes.BOOL

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == 0x0014:  # WM_ERASEBKGND
                return 1
            if msg == 0x0010:  # WM_CLOSE
                user32.DestroyWindow(hwnd)
                return 0
            if msg == 0x0002:  # WM_DESTROY
                user32.KillTimer(hwnd, 1)
                user32.PostQuitMessage(0)
                return 0
            if msg == 0x0113:  # WM_TIMER
                _SPLASH_STATE["frame"] = (_SPLASH_STATE["frame"] + 1) % 1000
                rect = RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rect))
                track = RECT(40, rect.bottom - 44, rect.right - 40, rect.bottom - 32)
                user32.InvalidateRect(hwnd, ctypes.byref(track), False)
                return 0
            if msg == 0x000F:  # WM_PAINT
                ps = PAINTSTRUCT()
                hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                rect = RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rect))
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                mem_dc = gdi32.CreateCompatibleDC(hdc)
                bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
                old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

                brush = gdi32.CreateSolidBrush(0xFFFFFF)
                user32.FillRect(mem_dc, ctypes.byref(rect), brush)
                gdi32.DeleteObject(brush)
                gdi32.SetBkMode(mem_dc, 1)
                title_rect = RECT(0, 28, rect.right, 82)
                status_rect = RECT(0, 92, rect.right, 142)
                title_font = gdi32.CreateFontW(
                    -28, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 0, 0,
                    "Microsoft YaHei UI",
                )
                status_font = gdi32.CreateFontW(
                    -17, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0,
                    "Microsoft YaHei UI",
                )
                old_title = gdi32.SelectObject(mem_dc, title_font)
                gdi32.SetTextColor(mem_dc, 0x1F2937)
                user32.DrawTextW(mem_dc, "DataPilot", -1, ctypes.byref(title_rect), 0x25)
                gdi32.SelectObject(mem_dc, status_font)
                gdi32.SetTextColor(mem_dc, 0x64748B)
                user32.DrawTextW(
                    mem_dc, _SPLASH_STATE["status"], -1,
                    ctypes.byref(status_rect), 0x25,
                )
                gdi32.SelectObject(mem_dc, old_title)
                gdi32.DeleteObject(title_font)
                gdi32.DeleteObject(status_font)

                track = RECT(40, rect.bottom - 44, rect.right - 40, rect.bottom - 32)
                track_brush = gdi32.CreateSolidBrush(0xE2E8F0)
                user32.FillRect(mem_dc, ctypes.byref(track), track_brush)
                gdi32.DeleteObject(track_brush)
                if _SPLASH_STATE["complete"]:
                    segment = RECT(track.left, track.top, track.right, track.bottom)
                    segment_brush = gdi32.CreateSolidBrush(0x059669)
                    user32.FillRect(mem_dc, ctypes.byref(segment), segment_brush)
                    gdi32.DeleteObject(segment_brush)
                else:
                    travel = max(1, track.right - track.left - 72)
                    offset = (_SPLASH_STATE["frame"] * 4) % travel
                    segment = RECT(track.left + offset, track.top, track.left + offset + 72, track.bottom)
                    segment_brush = gdi32.CreateSolidBrush(0x2563EB)
                    user32.FillRect(mem_dc, ctypes.byref(segment), segment_brush)
                    gdi32.DeleteObject(segment_brush)

                gdi32.BitBlt(hdc, 0, 0, width, height, mem_dc, 0, 0, 0x00CC0020)
                gdi32.SelectObject(mem_dc, old_bitmap)
                gdi32.DeleteObject(bitmap)
                gdi32.DeleteDC(mem_dc)
                user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        if _SPLASH_WNDPROC is None:
            _SPLASH_WNDPROC = WNDPROC(wndproc)

        hinstance = ctypes.windll.kernel32.GetModuleHandleW(None)
        if not _SPLASH_CLASS_ATOM:
            wc = WNDCLASSW()
            wc.lpfnWndProc = _SPLASH_WNDPROC
            wc.hInstance = hinstance
            wc.hCursor = user32.LoadCursorW(None, ctypes.cast(32512, wintypes.LPCWSTR))
            wc.hbrBackground = gdi32.GetStockObject(5)
            wc.lpszClassName = _SPLASH_CLASS_NAME
            _SPLASH_CLASS_ATOM = user32.RegisterClassW(ctypes.byref(wc))

        _SPLASH_STATE.update({"status": "正在初始化…", "complete": False, "frame": 0})
        x, y, width, height = desktop_startup_splash_geometry(area)
        hwnd = user32.CreateWindowExW(
            0x08000080,  # WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            _SPLASH_CLASS_NAME,
            "DataPilot 正在启动",
            0x80000000 | 0x00C00000,  # WS_POPUP | WS_BORDER
            x, y, width, height,
            None, None, hinstance, None,
        )
        if not hwnd:
            return None
        user32.SetTimer(hwnd, 1, 40, None)
        user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0100)
        user32.ShowWindow(hwnd, 5)
        user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0100)
        return _StartupSplash(hwnd)
    except Exception:
        return None


def _start_startup_splash(area):
    ready = threading.Event()
    holder = {}

    def run():
        try:
            import ctypes
            from ctypes import wintypes

            splash = _create_startup_splash(area)
            holder["splash"] = splash
            ready.set()
            if not splash:
                return

            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                    ("wParam", wintypes.WPARAM), ("lParam", wintypes.LPARAM),
                    ("time", wintypes.DWORD),
                    ("pt", ctypes.c_long * 2),
                ]

            user32 = ctypes.windll.user32
            user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = ctypes.c_int
            user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
            user32.TranslateMessage.restype = wintypes.BOOL
            user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
            user32.DispatchMessageW.restype = ctypes.c_ssize_t
            msg = MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            ready.set()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    ready.wait(1)
    return thread, holder


def start_startup_splash():
    """Start the native initialization splash and return its session tuple."""
    return _start_startup_splash(_target_work_area())


def close_startup_splash(session):
    """Close a splash session created by start_startup_splash()."""
    if not session:
        return
    thread, holder = session
    splash = holder.get("splash")
    if splash is not None:
        try:
            splash.close()
        except Exception:
            pass
        holder["splash"] = None
    if thread is not None:
        thread.join(timeout=2)


def desktop_icon_path():
    return resource_dir() / "tools" / "mcp-app-icon.ico"


def desktop_loading_html():
    """Blank bootstrap page; the native splash owns all initialization messaging."""
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
  html, body { height: 100%; margin: 0; background: #F3F6FA; }
</style></head><body></body></html>"""


def desktop_error_html(message):
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; }}
  html, body {{ height: 100%; margin: 0; }}
  body {{ display: grid; place-items: center; background: #F3F6FA; color: #1F2937;
         font: 14px/1.6 "Microsoft YaHei UI", system-ui, sans-serif; }}
  .card {{ width: min(520px, 86vw); padding: 32px; background: #fff;
          border: 1px solid #FECACA; border-radius: 12px; box-shadow: 0 12px 36px rgba(15,23,42,.12); }}
  h1 {{ margin: 0 0 12px; font-size: 20px; color: #B91C1C; }}
  p {{ margin: 0 0 12px; }}
  small {{ color: #64748B; }}
</style></head><body><div class="card"><h1>DataPilot 启动失败</h1>
<p>{escape(str(message))}</p><small>请关闭窗口后重新双击 DataPilot 图标。</small></div></body></html>"""


def _read_theme_dark() -> bool:
    try:
        import json
        from db_auto_router.runtime_paths import application_base_dir

        path = application_base_dir() / "ui-theme.json"
        return bool(json.loads(path.read_text(encoding="utf-8")).get("dark"))
    except Exception:
        return False


def _colorref(rgb: str) -> int:
    """Convert #RRGGBB to a Win32 COLORREF (0x00BBGGRR)."""
    rgb = rgb.lstrip("#")
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return (b << 16) | (g << 8) | r


def _native_theme_colors(dark: bool) -> dict:
    """Caption/text/border matched to the web header surface (styles.css)."""
    if dark:
        return {
            "caption": _colorref("1E293B"),
            "text": _colorref("E5E7EB"),
            "border": _colorref("334155"),
        }
    return {
        "caption": _colorref("FFFFFF"),
        "text": _colorref("1F2937"),
        "border": _colorref("D8DEE9"),
    }


def _apply_native_theme(window, dark: bool) -> bool:
    """Match the pywebview native title bar to the web theme via DWM."""
    if sys.platform != "win32" or window is None:
        return False
    try:
        import ctypes

        hwnd = window.native.Handle.ToInt32()
        colors = _native_theme_colors(dark)
        attributes = [
            (20, 1 if dark else 0),
            (35, colors["caption"]),
            (36, colors["text"]),
            (34, colors["border"]),
        ]
        for attr, value in attributes:
            param = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(param), ctypes.sizeof(param)
            )
        return True
    except Exception:
        return False


def apply_window_icon(window, icon_path):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        hicon = user32.LoadImageW(None, str(icon_path), 1, 0, 0, 0x10)
        if hicon:
            hwnd = window.native.Handle.ToInt32()
            user32.SendMessageW(hwnd, 0x0080, 0, hicon)
            user32.SendMessageW(hwnd, 0x0080, 1, hicon)
            window._datapilot_hicon = hicon
    except Exception:
        pass


def configure_webview(webview):
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False


def run_desktop(backend=None, claim_instance=True, startup_splash=None):
    if claim_instance and not claim_or_restore_webui():
        close_startup_splash(startup_splash)
        return

    splash_thread, splash_holder = startup_splash or (None, {})
    try:
        import webview
    except Exception:
        close_startup_splash(startup_splash or (splash_thread, splash_holder))
        raise

    configure_webview(webview)
    token = secrets.token_urlsafe(32)
    sock, port = choose_free_port()
    closing = threading.Event()
    server = None
    server_thread = None
    bridge = JsBridge(token)
    window = webview.create_window(
        "DataPilot · MCP 数据源控制台",
        html=desktop_loading_html(),
        **desktop_window_options(_target_work_area()),
        background_color="#F3F6FA",
        js_api=bridge,
        hidden=True,
    )
    bridge.bind_window(window)
    _apply_native_theme(window, _read_theme_dark())

    main_url_requested = False
    finishing = False
    showing_error = False

    def reveal_main_window():
        if closing.is_set():
            return
        _apply_native_theme(window, _read_theme_dark())
        close_startup_splash((splash_thread, splash_holder))
        try:
            window.show()
        except Exception:
            pass

    def finish_startup():
        nonlocal finishing
        if finishing or closing.is_set():
            return
        finishing = True
        splash = splash_holder.get("splash")
        if splash is not None:
            try:
                splash.complete()
            except Exception:
                pass
        threading.Timer(0.35, reveal_main_window).start()

    def start_services():
        nonlocal server, server_thread, main_url_requested, showing_error
        splash = splash_holder.get("splash")
        try:
            if splash:
                splash.set_status("正在加载数据源配置…")
            import uvicorn
            from db_auto_router.configbackend import get_backend
            from db_auto_router.webui.server import build_app

            active_backend = backend or get_backend()[0]
            if splash:
                splash.set_status("正在启动...")
            app = build_app(backend=active_backend, token=token)
            server = uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
            )
            server_thread = threading.Thread(
                target=server.run,
                kwargs={"sockets": [sock]},
                daemon=True,
            )
            server_thread.start()
            if not _wait_until_ready(port):
                raise RuntimeError("本地 Web UI 服务启动超时")
            if not closing.is_set():
                if splash:
                    splash.set_status("正在打开主窗口…")
                main_url_requested = True
                window.load_url(f"http://127.0.0.1:{port}/?desktop=1")
        except Exception as exc:
            showing_error = True
            if splash:
                splash.set_status("初始化失败")
            if not closing.is_set():
                try:
                    window.load_html(desktop_error_html(exc))
                except Exception:
                    pass
                finish_startup()

    def close_splash():
        splash = splash_holder.get("splash")
        if splash is not None:
            try:
                splash.close()
            except Exception:
                pass
            splash_holder["splash"] = None

    def on_shown():
        if not closing.is_set():
            threading.Thread(target=start_services, daemon=True).start()

    def on_loaded():
        if closing.is_set() or finishing:
            return
        if main_url_requested or showing_error:
            finish_startup()

    window.events.shown += on_shown
    window.events.loaded += on_loaded
    window.events.closed += lambda: closing.set()
    window.events.before_show += lambda: apply_window_icon(window, desktop_icon_path())
    try:
        webview.start(
            gui=_webview_gui(),
            debug=False,
            private_mode=True,
            icon=str(desktop_icon_path()),
        )
    finally:
        closing.set()
        close_splash()
        if splash_thread is not None:
            splash_thread.join(timeout=2)
        if server is not None:
            server.should_exit = True
        if server_thread is not None:
            server_thread.join(timeout=5)
        sock.close()
