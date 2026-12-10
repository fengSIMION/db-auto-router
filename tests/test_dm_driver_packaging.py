import sys
from pathlib import Path
from unittest.mock import MagicMock

import db_auto_router.console as console
import db_auto_router.drivers as drivers

ROOT = Path(__file__).resolve().parents[1]


def test_get_driver_dm_registers_dpi_before_dmpython(monkeypatch):
    calls = []
    monkeypatch.setattr(drivers, "_cache", {})
    monkeypatch.setattr(
        drivers.importlib, "import_module",
        lambda name: calls.append(name) or MagicMock(__name__=name),
    )
    drivers.get_driver("dm")
    assert calls.index("dmdpi") < calls.index("dmPython")


def test_install_driver_in_frozen_exe_gives_clear_message_without_pip(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("frozen 模式不应执行 pip")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(console.subprocess, "run", boom)
    result = console.install_driver("dmPython")
    assert result["ok"] is False
    assert "内置" in result["message"]
    assert "pip install" not in result["message"]


def test_spec_bundles_dm_dpi_runtime_and_sqlglot_dialects():
    spec = (ROOT / "packaging" / "data-pilot.spec").read_text(encoding="utf-8")
    assert '"dmdpi"' in spec
    assert 'collect_submodules("sqlglot.dialects")' in spec
    assert '"dpi"' in spec
    assert "binaries=dm_binaries" in spec


def test_probe_connection_dm_uses_lazy_driver_loader(monkeypatch):
    import db_auto_router.console as console
    import db_auto_router.drivers as drivers

    fake = MagicMock()
    recorded = []
    monkeypatch.setattr(drivers, "get_driver", lambda db_type: recorded.append(db_type) or fake)
    result = console.probe_connection("dm", "127.0.0.1:5236", "SYSDBA", "pwd")
    assert recorded == ["dm"]
    assert result["connected"] is True
