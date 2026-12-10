# -*- coding: utf-8 -*-
"""Persistent, process-safe datasource health metadata."""
from __future__ import annotations

import json
import threading
from datetime import datetime

from db_auto_router.runtime_paths import application_base_dir

_CACHE = {}
_LOCK = threading.RLock()
_LOADED_PATH = None


def _path():
    return application_base_dir() / "datasource-health.json"


def _key(directory: str, code: str) -> str:
    return f"{directory}|{code}"


def _load():
    global _LOADED_PATH
    path = _path()
    if _LOADED_PATH == str(path):
        return
    _CACHE.clear()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                _CACHE.update({str(k): v for k, v in data.items() if isinstance(v, dict)})
        except (OSError, ValueError):
            pass
    _LOADED_PATH = str(path)


def _save():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def record_health(directory: str, code: str, details: dict):
    item = dict(details or {})
    item["last_tested_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    with _LOCK:
        _load()
        _CACHE[_key(directory, code)] = item
        _save()
    return dict(item)


def get_health(directory: str, code: str) -> dict:
    with _LOCK:
        _load()
        return dict(_CACHE.get(_key(directory, code), {}))


def all_health() -> dict:
    with _LOCK:
        _load()
        return {key: dict(value) for key, value in _CACHE.items()}


def remove_health(directory: str, code: str):
    with _LOCK:
        _load()
        _CACHE.pop(_key(directory, code), None)
        _save()
