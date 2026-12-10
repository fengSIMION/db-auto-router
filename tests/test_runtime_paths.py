import sys
from pathlib import Path

from db_auto_router.runtime_paths import application_base_dir, launcher_path, resource_dir


def test_application_base_dir_uses_repo_root_in_source_mode(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert application_base_dir() == Path(__file__).resolve().parents[1]


def test_application_base_dir_uses_executable_dir_when_frozen(monkeypatch, tmp_path):
    executable = tmp_path / "DataPilot.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    assert application_base_dir() == tmp_path


def test_resource_dir_uses_meipass_when_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert resource_dir() == tmp_path


def test_application_base_dir_prefers_launcher_override_when_frozen(monkeypatch, tmp_path):
    cached_exe = tmp_path / "cache" / "DataPilot.exe"
    original_dir = tmp_path / "original"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(cached_exe))
    monkeypatch.setenv("DATAPILOT_APP_BASE_DIR", str(original_dir))

    assert application_base_dir() == original_dir


def test_application_base_dir_ignores_override_in_source_mode(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setenv("DATAPILOT_APP_BASE_DIR", str(tmp_path / "original"))

    assert application_base_dir() == Path(__file__).resolve().parents[1]


def test_launcher_path_prefers_original_launcher_when_frozen(monkeypatch, tmp_path):
    cached_exe = tmp_path / "cache" / "DataPilot.exe"
    launcher = tmp_path / "original" / "DataPilot.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(cached_exe))
    monkeypatch.setenv("DATAPILOT_LAUNCHER_PATH", str(launcher))

    assert launcher_path() == launcher


def test_launcher_path_falls_back_to_executable_when_frozen(monkeypatch, tmp_path):
    executable = tmp_path / "DataPilot.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.delenv("DATAPILOT_LAUNCHER_PATH", raising=False)

    assert launcher_path() == executable
