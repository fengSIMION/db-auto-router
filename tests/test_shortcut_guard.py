import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PS1 = ROOT / "tools" / "new_datasource_shortcut.ps1"


def _run_ps1(*extra):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1), *extra],
        capture_output=True, text=True,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="win32 only")
def test_ps1_keeps_existing_packaged_exe_shortcut(tmp_path):
    import win32com.client

    exe = tmp_path / "DataPilot.exe"
    exe.write_bytes(b"MZ")
    lnk_path = tmp_path / "DataPilot.lnk"
    sh = win32com.client.Dispatch("WScript.Shell")
    lnk = sh.CreateShortcut(str(lnk_path))
    lnk.TargetPath = str(exe)
    lnk.Save()

    result = _run_ps1("-Path", str(lnk_path))
    assert result.returncode == 0
    assert sh.CreateShortcut(str(lnk_path)).TargetPath == str(exe)

    forced = _run_ps1("-Path", str(lnk_path), "-Force")
    assert forced.returncode == 0
    assert sh.CreateShortcut(str(lnk_path)).TargetPath.lower().endswith("pythonw.exe")


@pytest.mark.skipif(sys.platform != "win32", reason="win32 only")
def test_ps1_creates_source_shortcut_when_missing(tmp_path):
    import win32com.client

    lnk_path = tmp_path / "DataPilot.lnk"
    result = _run_ps1("-Path", str(lnk_path))
    assert result.returncode == 0
    sh = win32com.client.Dispatch("WScript.Shell")
    assert sh.CreateShortcut(str(lnk_path)).TargetPath.lower().endswith("pythonw.exe")


def test_single_instance_restore_waits_longer_and_gives_feedback():
    src = (ROOT / "tools" / "windows_single_instance.py").read_text(encoding="utf-8")
    assert "range(100)" in src
    assert "MessageBoxW" in src
    cs = (ROOT / "packaging" / "cache_launcher.cs").read_text(encoding="utf-8")
    assert "attempt < 100" in cs
    assert "MessageBox.Show" in cs
