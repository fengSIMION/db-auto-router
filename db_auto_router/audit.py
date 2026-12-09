# -*- coding: utf-8 -*-
"""审计日志：每条工具调用落一行 JSON（时间/工具/数据源/SQL/耗时/结果），事后可追溯
——原 134–163 行"""

__author__ = "fengkeju"
import json
import time
import threading
import re
from datetime import date, timedelta
from pathlib import Path

from .config import AUDIT_ENABLED, AUDIT_LOG_DIR, AUDIT_SCAN_DAYS, AUDIT_RETAIN_DAYS
from .logcfg import logger

_audit_lock = threading.Lock()


def audit_log(tool: str, db_code: str, sql: str, *, status: str, detail: str = "", execution_time_ms: float = None, rows: int = None, txn_id: str = None, project_name: str = "", workspace_dir: str = "") -> None:
    """写审计日志（JSONL，按天分文件）。失败不抛异常，只记 stderr，不影响主流程"""
    if not AUDIT_ENABLED:
        return
    try:
        audit_dir = Path(AUDIT_LOG_DIR)
        audit_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "tool": tool,
            "db_code": db_code or "",
            "project_name": project_name or "",
            "workspace_dir": workspace_dir or "",
            "sql": (sql or "").strip()[:4000],
            "status": status,
            "detail": detail[:500],
            "execution_time_ms": execution_time_ms,
            "rows": rows,
        }
        if txn_id:
            entry["txn_id"] = txn_id
        fname = audit_dir / f"audit-{time.strftime('%Y%m%d')}.jsonl"
        with _audit_lock:
            with open(fname, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except Exception as e:
        logger.warning(f"审计日志写入失败（不影响主流程）: {e}")


_AUDIT_FILE_RE = re.compile(r"^audit-(\d{8})\.jsonl$")


def _audit_file_day(fp: Path) -> str | None:
    """从审计文件名取 YYYYMMDD；不符合命名的返回 None。"""
    match = _AUDIT_FILE_RE.match(fp.name)
    return match.group(1) if match else None


def read_audit_entries(limit: int = 20, tool: str | None = None,
                       db_code: str | None = None, days: int | None = None,
                       project_name: str | None = None,
                       workspace_dir: str | None = None) -> dict:
    """读取审计日志，按时间倒序返回；days=None 使用配置，0 表示不限天数。"""
    if not AUDIT_ENABLED:
        return {
            "entries": [],
            "message": "审计日志已关闭（MCP_AUDIT_LOG_DIR=off）",
            "total_scanned": 0,
            "files_scanned": 0,
            "scan_days": 0,
            "audit_dir": AUDIT_LOG_DIR,
        }

    limit = max(1, min(int(limit), 500))
    audit_dir = Path(AUDIT_LOG_DIR)
    scan_days = AUDIT_SCAN_DAYS if days is None else max(0, int(days))
    files = sorted(audit_dir.glob("audit-*.jsonl"), reverse=True)
    if scan_days > 0:
        cutoff = (date.today() - timedelta(days=scan_days)).strftime("%Y%m%d")
        files = [fp for fp in files if (_audit_file_day(fp) or "99999999") >= cutoff]

    entries = []
    for fp in files:
        try:
            with open(fp, "r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except Exception:
                        continue
                    if tool and entry.get("tool") != tool:
                        continue
                    if db_code and entry.get("db_code") != db_code:
                        continue
                    if project_name and entry.get("project_name") != project_name:
                        continue
                    if workspace_dir and entry.get("workspace_dir") != workspace_dir:
                        continue
                    entries.append(entry)
        except Exception:
            continue

    entries.sort(key=lambda item: item.get("ts", ""), reverse=True)
    return {
        "entries": entries[:limit],
        "total_scanned": len(entries),
        "files_scanned": len(files),
        "scan_days": scan_days,
        "audit_dir": str(audit_dir.resolve()),
    }


def cleanup_old_audit_logs(retain_days: int) -> list[str]:
    """删除超过保留天数的审计日志文件，返回被删文件名。"""
    if retain_days <= 0 or not AUDIT_ENABLED:
        return []
    audit_dir = Path(AUDIT_LOG_DIR)
    cutoff = (date.today() - timedelta(days=retain_days)).strftime("%Y%m%d")
    removed = []
    for fp in sorted(audit_dir.glob("audit-*.jsonl")):
        day = _audit_file_day(fp)
        if day and day < cutoff:
            try:
                fp.unlink()
                removed.append(fp.name)
                logger.info(f"删除过期审计日志: {fp.name}（早于 {cutoff}）")
            except OSError as exc:
                logger.warning(f"删除过期审计日志失败 {fp.name}: {exc}")
    return removed
