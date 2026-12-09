import subprocess
import sys

import pytest

sys.path.insert(0, "tools")

import manage_datasources_gui as GUI
from db_auto_router import console


def test_test_conn_raises_missing_driver_with_package(monkeypatch):
    def missing_driver(**_kwargs):
        raise ImportError("driver not installed")

    monkeypatch.setattr("db_auto_router.drivers.connect_mysql", missing_driver)

    with pytest.raises(GUI.MissingDriverError) as exc_info:
        GUI.test_conn("mysql", "127.0.0.1:3306", "user", "pwd", "demo")

    assert exc_info.value.db_type == "mysql"
    assert exc_info.value.package == "mysql-connector-python"


def test_test_conn_keeps_non_import_failures_as_result(monkeypatch):
    def fail_connect(**_kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr("db_auto_router.drivers.connect_mysql", fail_connect)

    ok, message = GUI.test_conn("mysql", "127.0.0.1:3306", "user", "pwd", "demo")

    assert ok is False
    assert "connection refused" in message


def test_pip_python_uses_sibling_python_exe(monkeypatch, tmp_path):
    pythonw = tmp_path / "pythonw.exe"
    python_exe = tmp_path / "python.exe"
    pythonw.write_bytes(b"")
    python_exe.write_bytes(b"")
    monkeypatch.setattr(console.sys, "executable", str(pythonw))

    assert console._pip_python_executable() == str(python_exe)


def test_install_driver_uses_expected_command(monkeypatch):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(console, "_pip_python_executable", lambda: "C:/Python/python.exe")
    monkeypatch.setattr(console.subprocess, "run", fake_run)

    result = GUI.install_driver("mysql-connector-python")

    assert captured["cmd"] == [
        "C:/Python/python.exe",
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        "mysql-connector-python",
    ]
    assert captured["kwargs"]["capture_output"] is True
    assert captured["kwargs"]["text"] is True
    assert captured["kwargs"]["timeout"] == 300
    assert result["ok"] is True
    assert result["returncode"] == 0


def test_install_driver_rejects_unknown_package():
    with pytest.raises(ValueError):
        GUI.install_driver("not-a-real-driver; rm -rf /")


def test_install_driver_reports_failure(monkeypatch):
    def fake_run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="stdout", stderr="stderr")

    monkeypatch.setattr(console, "_pip_python_executable", lambda: "python")
    monkeypatch.setattr(console.subprocess, "run", fake_run)

    result = GUI.install_driver("mysql-connector-python")

    assert result["ok"] is False
    assert result["returncode"] == 1
    assert "stderr" in result["output"]


def test_install_driver_reports_timeout(monkeypatch):
    def fake_run(cmd, **_kwargs):
        raise subprocess.TimeoutExpired(
            cmd, 300, output=b"partial stdout", stderr=b"timeout stderr"
        )

    monkeypatch.setattr(console, "_pip_python_executable", lambda: "python")
    monkeypatch.setattr(console.subprocess, "run", fake_run)

    result = GUI.install_driver("mysql-connector-python")

    assert result["ok"] is False
    assert result["returncode"] is None
    assert "超时" in result["message"]
    assert "timeout stderr" in result["output"]


def test_run_async_opens_install_dialog_and_retests(monkeypatch):
    import threading

    created = threading.Event()
    shown = threading.Event()
    dialogs = []
    results = []
    test_calls = []

    class FakeWin:
        def configure(self, **_kwargs):
            pass

        def after(self, _delay, callback):
            callback()

    class FakeDialog:
        def __init__(self, win, error, on_installed):
            dialogs.append((win, error, on_installed))
            created.set()

    monkeypatch.setattr(GUI, "DriverInstallDialog", FakeDialog)
    monkeypatch.setattr(
        GUI.messagebox,
        "showinfo",
        lambda *args, **_kwargs: (results.append(args), shown.set()),
    )

    def flaky_test():
        test_calls.append(1)
        if len(test_calls) == 1:
            raise GUI.MissingDriverError("mysql", "mysql-connector-python")
        return True, "connected"

    GUI.run_async(FakeWin(), flaky_test)

    assert created.wait(2)
    assert len(test_calls) == 1
    assert dialogs[0][1].package == "mysql-connector-python"

    dialogs[0][2]()

    assert shown.wait(2)
    assert len(test_calls) == 2
    assert "connected" in results[0][1]
