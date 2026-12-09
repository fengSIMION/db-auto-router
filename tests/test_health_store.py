# -*- coding: utf-8 -*-
"""Persistent datasource health metadata tests."""
import json

from db_auto_router import health_store


def test_record_and_get_health(tmp_path, monkeypatch):
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)

    health_store.record_health("*", "demo", {
        "status": "up",
        "latency_ms": 12,
        "server_version": "MySQL 8.0",
        "last_error": "",
    })

    item = health_store.get_health("*", "demo")
    assert item["status"] == "up"
    assert item["latency_ms"] == 12
    assert item["server_version"] == "MySQL 8.0"
    assert item["last_tested_at"]


def test_health_store_survives_reload(tmp_path, monkeypatch):
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    health_store.record_health("*", "demo", {"status": "down", "last_error": "refused"})

    health_store._CACHE.clear()
    health_store._LOADED_PATH = None
    item = health_store.get_health("*", "demo")

    assert item["status"] == "down"
    assert item["last_error"] == "refused"


def test_remove_health(tmp_path, monkeypatch):
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    health_store.record_health("*", "demo", {"status": "up"})

    health_store.remove_health("*", "demo")

    assert health_store.get_health("*", "demo") == {}


def test_corrupt_health_file_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(health_store, "application_base_dir", lambda: tmp_path)
    (tmp_path / "datasource-health.json").write_text("not-json", encoding="utf-8")
    health_store._CACHE.clear()

    assert health_store.all_health() == {}
