# -*- coding: utf-8 -*-
import json
from datetime import datetime, timedelta

from db_auto_router import audit


def _write_day(audit_dir, day, entries):
    path = audit_dir / f"audit-{day}.jsonl"
    path.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in entries) + "\n", encoding="utf-8")


def test_read_audit_entries_filters_sorts_and_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "AUDIT_ENABLED", True)
    monkeypatch.setattr(audit, "AUDIT_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(audit, "AUDIT_SCAN_DAYS", 30)
    today = datetime.now()
    _write_day(tmp_path, today.strftime("%Y%m%d"), [
        {"ts": "2026-12-06 10:00:00", "tool": "query", "db_code": "demo", "project_name": "Alpha", "workspace_dir": "D:/alpha", "sql": "SELECT 1", "status": "ok"},
        {"ts": "2026-12-06 11:00:00", "tool": "execute", "db_code": "demo", "project_name": "Beta", "workspace_dir": "D:/beta", "sql": "UPDATE t SET x=1", "status": "ok"},
    ])
    _write_day(tmp_path, (today - timedelta(days=1)).strftime("%Y%m%d"), [
        {"ts": "2026-12-05 09:00:00", "tool": "query", "db_code": "other", "sql": "SELECT 2", "status": "ok"},
    ])

    result = audit.read_audit_entries(limit=1, tool="query", db_code="demo", days=30)

    assert result["total_scanned"] == 1
    assert result["files_scanned"] == 2
    assert result["entries"][0]["sql"] == "SELECT 1"
    assert result["entries"][0]["project_name"] == "Alpha"
    assert result["entries"][0]["workspace_dir"] == "D:/alpha"
    assert result["audit_dir"] == str(tmp_path.resolve())

    filtered = audit.read_audit_entries(project_name="Beta", workspace_dir="D:/beta")
    assert filtered["total_scanned"] == 1
    assert filtered["entries"][0]["sql"] == "UPDATE t SET x=1"


def test_read_audit_entries_reports_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "AUDIT_ENABLED", False)
    monkeypatch.setattr(audit, "AUDIT_LOG_DIR", "off")

    result = audit.read_audit_entries()

    assert result["entries"] == []
    assert "关闭" in result["message"]


def test_audit_log_writes_project_and_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "AUDIT_ENABLED", True)
    monkeypatch.setattr(audit, "AUDIT_LOG_DIR", str(tmp_path))

    audit.audit_log(
        "query", "demo_db", "SELECT 1", status="ok",
        project_name="Alpha CRM", workspace_dir="D:/workspace/alpha",
    )

    files = list(tmp_path.glob("audit-*.jsonl"))
    assert len(files) == 1
    entry = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert entry["project_name"] == "Alpha CRM"
    assert entry["workspace_dir"] == "D:/workspace/alpha"
