import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import manage_datasources_gui as GUI


def _fake_app(kind):
    return SimpleNamespace(
        backend=SimpleNamespace(kind=kind),
        on_refresh=lambda: None,
        on_copy=lambda: None,
        on_add=lambda: None,
        on_edit=lambda: None,
        on_delete=lambda: None,
        on_test=lambda: None,
        on_reset_cols=lambda: None,
    )


def test_sqlite_toolbar_hides_refresh_button():
    actions = GUI._toolbar_actions(_fake_app("sqlite"))

    assert "刷新数据源" not in dict(actions)


def test_mysql_toolbar_keeps_refresh_button():
    app = _fake_app("mysql")
    actions = GUI._toolbar_actions(app)

    assert actions[0][0] == "刷新数据源"
    assert dict(actions)["刷新数据源"] == app.on_refresh


@pytest.mark.parametrize("kind", ["sqlite", "mysql"])
def test_toolbar_keeps_other_actions(kind):
    actions = GUI._toolbar_actions(_fake_app(kind))

    assert [text for text, _cmd in actions if text != "刷新数据源"] == [
        "复制", "添加", "编辑", "删除", "测试连接", "重置列宽",
    ]
