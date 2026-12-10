# -*- coding: utf-8 -*-
from db_auto_router import datasources


def test_sqlite_datasource_carries_project_and_workspace(tmp_path, monkeypatch):
    db_path = tmp_path / "datasources.db"
    monkeypatch.setattr(datasources, "SQLITE_DB_PATH", str(db_path))
    conn = datasources._sqlite_connect()
    try:
        conn.execute(
            "INSERT INTO mcp_datasource_config "
            "(dir_path, db_name, db_code, db_type, conn_url, db_user, db_password, is_default, write_confirm) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("D:/workspace/alpha", "Alpha CRM", "alpha_db", "mysql",
             "127.0.0.1:3306", "root", "secret", 1, 1),
        )
        conn.commit()
    finally:
        conn.close()

    sources = datasources._load_datasources_sqlite("D:/workspace/alpha")

    assert sources["alpha_db"]["project_name"] == "Alpha CRM"
    assert sources["alpha_db"]["workspace_dir"] == "D:/workspace/alpha"
