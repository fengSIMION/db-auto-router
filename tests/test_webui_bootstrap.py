import os
from pathlib import Path

from db_auto_router.webui.bootstrap import load_project_env


def test_load_project_env_reads_temp_env(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        "MCP_CONFIG_MODE=sqlite\nMCP_CONFIG_SQLITE_PATH=datasources.db\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("MCP_CONFIG_MODE", raising=False)
    monkeypatch.delenv("MCP_CONFIG_SQLITE_PATH", raising=False)

    assert load_project_env(tmp_path) is True
    assert os.environ["MCP_CONFIG_MODE"] == "sqlite"
    assert os.environ["MCP_CONFIG_SQLITE_PATH"] == "datasources.db"


def test_webui_entry_loads_env_before_importing_config():
    source = Path("tools/webui_app.py").read_text(encoding="utf-8")
    load_pos = source.index("load_project_env()")
    config_pos = source.index("from db_auto_router import config as cfg")
    backend_pos = source.index("from db_auto_router.configbackend import get_backend")
    assert load_pos < config_pos < backend_pos
