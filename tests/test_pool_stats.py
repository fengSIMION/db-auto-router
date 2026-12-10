# -*- coding: utf-8 -*-
"""Connection pool statistics tests."""
from db_auto_router import pool


def test_pool_stats_are_zero_for_unknown_datasource():
    stats = pool.pool_stats_for({
        "db_type": "mysql",
        "conn_url": "127.0.0.1:3306",
        "db_code": "missing",
        "db_user": "root",
        "db_password": "x",
    })
    assert stats == {"idle": 0, "in_use": 0, "total": 0}


def test_pool_global_stats_shape():
    stats = pool.pool_stats()
    assert stats["max_size"] == pool.MAX_POOL_SIZE
    assert stats["idle"] >= 0
    assert stats["in_use"] >= 0
    assert stats["total"] == stats["idle"] + stats["in_use"]
