# -*- coding: utf-8 -*-
"""First-run setup for frozen DataPilot executables."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from db_auto_router.runtime_paths import application_base_dir, launcher_path
from db_auto_router.webui.bootstrap import get_build_mode, load_project_env


def _env_path() -> Path:
    return application_base_dir() / ".env"


def _dotenv_quote(value) -> str:
    text = str(value)
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\n", "\\n").replace("\r", "\\r")
    return f'"{text}"'


def write_minimal_mysql_env(env_path: Path, host: str, port: int, user: str, password: str):
    """Write only customer-facing MySQL connection fields."""
    env_path = Path(env_path)
    env_path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join([
        f"MCP_CONFIG_HOST={_dotenv_quote(host)}",
        f"MCP_CONFIG_PORT={int(port)}",
        f"MCP_CONFIG_USER={_dotenv_quote(user)}",
        f"MCP_CONFIG_PASSWORD={_dotenv_quote(password)}",
        "",
    ])
    temp_path = env_path.with_suffix(env_path.suffix + ".tmp")
    temp_path.write_text(content, encoding="utf-8")
    temp_path.replace(env_path)


def mcp_configuration_error():
    """Return an error message when MCP mode cannot start."""
    if not getattr(sys, "frozen", False):
        return None
    if get_build_mode() == "mysql" and not _env_path().exists():
        app_name = "DataPilot.app" if sys.platform == "darwin" else "DataPilot.exe"
        return (
            f"MySQL 版 DataPilot 尚未配置。请先打开 {app_name}，"
            "在连接配置窗口中填写 MySQL 配置库信息并保存。"
        )
    return None


def create_desktop_shortcut() -> bool:
    """Create or update DataPilot.lnk using the Windows shell."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    target = str(launcher_path())
    workdir = str(application_base_dir())
    script = (
        "$ErrorActionPreference='Stop';"
        "$sh=New-Object -ComObject WScript.Shell;"
        "$desktop=[Environment]::GetFolderPath('Desktop');"
        "$path=Join-Path $desktop 'DataPilot.lnk';"
        "$lnk=$sh.CreateShortcut($path);"
        "$lnk.TargetPath=$env:DATAPILOT_TARGET;"
        "$lnk.WorkingDirectory=$env:DATAPILOT_WORKDIR;"
        "$lnk.IconLocation=($env:DATAPILOT_TARGET + ',0');"
        "$lnk.Description='DataPilot · MCP 数据源控制台';"
        "$lnk.WindowStyle=1;"
        "$lnk.Save()"
    )
    env = os.environ.copy()
    env["DATAPILOT_TARGET"] = target
    env["DATAPILOT_WORKDIR"] = workdir
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _test_mysql_connection(host: str, port: int, user: str, password: str):
    from db_auto_router.drivers import connect_mysql

    conn = connect_mysql(
        host=host,
        port=port,
        user=user,
        password=password,
        database="mcp",
        charset="utf8mb4",
        connection_timeout=5,
        autocommit=True,
    )
    conn.close()


def run_mysql_setup_dialog(env_path: Path) -> bool:
    """Show the first-run MySQL connection dialog."""
    from tkinter import Tk, Toplevel, ttk, messagebox

    env_path = Path(env_path)
    root = Tk()
    root.withdraw()
    window = Toplevel(root)
    window.title("DataPilot · MySQL 配置库连接")
    window.resizable(False, False)
    window.grab_set()

    ttk.Label(window, text="首次使用需要连接 MySQL 配置库", font=("Microsoft YaHei UI", 12, "bold")).grid(
        row=0, column=0, columnspan=3, padx=18, pady=(16, 4), sticky="w"
    )
    ttk.Label(window, text="配置库名固定为 mcp；保存后只生成最小 .env 文件。").grid(
        row=1, column=0, columnspan=3, padx=18, pady=(0, 12), sticky="w"
    )

    fields = {}
    rows = [
        ("host", "地址", "127.0.0.1"),
        ("port", "端口", "3306"),
        ("user", "用户名", "root"),
        ("password", "密码", ""),
    ]
    for index, (key, label, default) in enumerate(rows, start=2):
        ttk.Label(window, text=label).grid(row=index, column=0, padx=(18, 8), pady=5, sticky="e")
        entry = ttk.Entry(window, width=34, show="*" if key == "password" else "")
        entry.insert(0, default)
        entry.grid(row=index, column=1, columnspan=2, padx=(0, 18), pady=5, sticky="ew")
        fields[key] = entry

    ttk.Label(window, text="数据库名").grid(row=6, column=0, padx=(18, 8), pady=5, sticky="e")
    db_entry = ttk.Entry(window, width=34)
    db_entry.insert(0, "mcp")
    db_entry.configure(state="readonly")
    db_entry.grid(row=6, column=1, columnspan=2, padx=(0, 18), pady=5, sticky="ew")

    status = ttk.Label(window, text="", foreground="#B91C1C")
    status.grid(row=7, column=0, columnspan=3, padx=18, pady=(4, 0), sticky="w")

    result = {"saved": False}

    def values():
        host = fields["host"].get().strip()
        user = fields["user"].get().strip()
        password = fields["password"].get()
        try:
            port = int(fields["port"].get().strip())
        except ValueError:
            raise ValueError("端口必须是数字")
        if not host:
            raise ValueError("请填写 MySQL 地址")
        if not user:
            raise ValueError("请填写用户名")
        if not 1 <= port <= 65535:
            raise ValueError("端口必须在 1–65535 之间")
        return host, port, user, password

    def test_connection(show_success: bool = True):
        status.configure(text="正在测试连接…", foreground="#2563EB")
        window.update_idletasks()
        try:
            _test_mysql_connection(*values())
        except Exception as exc:
            status.configure(text=f"连接失败：{exc}", foreground="#B91C1C")
            if show_success:
                messagebox.showerror("连接失败", str(exc), parent=window)
            return False
        status.configure(text="连接成功", foreground="#15803D")
        if show_success:
            messagebox.showinfo("连接成功", "MySQL 配置库连接正常。", parent=window)
        return True

    def save_and_continue():
        if not test_connection(show_success=False):
            messagebox.showerror("无法保存", "请先修正连接信息，测试通过后再保存。", parent=window)
            return
        host, port, user, password = values()
        write_minimal_mysql_env(env_path, host, port, user, password)
        result["saved"] = True
        window.destroy()

    def cancel():
        window.destroy()

    buttons = ttk.Frame(window)
    buttons.grid(row=8, column=0, columnspan=3, padx=18, pady=14, sticky="e")
    ttk.Button(buttons, text="测试连接", command=lambda: test_connection(True)).pack(side="left", padx=6)
    ttk.Button(buttons, text="保存并继续", command=save_and_continue).pack(side="left", padx=6)
    ttk.Button(buttons, text="取消", command=cancel).pack(side="left", padx=6)

    window.protocol("WM_DELETE_WINDOW", cancel)
    window.wait_window()
    root.destroy()
    return result["saved"]


def needs_gui_initialization() -> bool:
    """Return whether the frozen GUI still needs first-run setup."""
    if not getattr(sys, "frozen", False):
        return False

    mode = get_build_mode() or "sqlite"
    if mode == "sqlite":
        from db_auto_router.configbackend import SqliteBackend

        return not Path(SqliteBackend().path).exists()
    if mode == "mysql":
        return not _env_path().exists()
    return False


def ensure_gui_configuration() -> bool:
    """Prepare frozen executables before the main GUI imports configuration."""
    if not getattr(sys, "frozen", False):
        return True

    mode = get_build_mode() or "sqlite"
    if mode == "sqlite":
        from db_auto_router.configbackend import SqliteBackend

        backend = SqliteBackend()
        if not Path(backend.path).exists():
            backend.initialize()
        create_desktop_shortcut()
        return True

    if mode == "mysql":
        if _env_path().exists():
            return True
        if not run_mysql_setup_dialog(_env_path()):
            return False
        load_project_env()
        return True

    return True
