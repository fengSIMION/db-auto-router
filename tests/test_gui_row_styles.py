# -*- coding: utf-8 -*-
"""数据源管理主表的行样式：项目色条 + 斑马纹。

项目分组由最左侧 4px 色条承担，行背景只承担隔行可读性，文字统一使用深色。
三个视觉通道互不兼职：项目色条 = 哪个项目，斑马纹/格栅线 = 行边界，字色 = 正文。
"""

__author__ = "fengkeju"
import os
import re
import sys
from types import MethodType

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import manage_datasources_gui as GUI  # noqa: E402

LAYER_OPTIONS = {
    "odd": {"background"},
    "even": {"background"},
}


def _options_of(tag):
    if tag in LAYER_OPTIONS:
        return LAYER_OPTIONS[tag]
    raise AssertionError(f"未登记的 tag: {tag!r}")


def _lum(hexs):
    r, g, b = (int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_dir_colors_are_plain_hex_values():
    colors = GUI.App.DIR_COLORS
    assert colors, "DIR_COLORS 不能为空"
    for color in colors:
        assert isinstance(color, str), f"每一项就是颜色串，得到 {color!r}"
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", color), f"不是 #RRGGBB: {color!r}"


def test_dir_colors_are_distinct():
    lowered = [color.lower() for color in GUI.App.DIR_COLORS]
    assert len(set(lowered)) == len(lowered), f"项目色条撞色: {lowered}"


def test_no_deep_shade_list_anymore():
    assert not hasattr(GUI.App, "DIR_COLORS_DEEP")


def test_text_color_is_readable_on_surface_and_zebra():
    for background in (GUI.THEME["surface"], GUI.THEME["zebra"]):
        ratio = _contrast(GUI.App.TEXT_COLOR, background)
        assert ratio >= 4.5, (
            f"正文 {GUI.App.TEXT_COLOR} 压在 {background} 上只有 {ratio:.2f}:1"
        )


def test_text_color_is_dark_in_absolute_terms():
    assert _lum(GUI.App.TEXT_COLOR) < 0.25


def test_grid_line_is_visible_against_surface_and_zebra():
    for background in (GUI.THEME["surface"], GUI.THEME["zebra"]):
        ratio = _contrast(GUI._GRID_COLOR, background)
        assert ratio >= 1.8, (
            f"格栅线 {GUI._GRID_COLOR} 压在 {background} 上只有 {ratio:.2f}:1"
        )


def test_grid_line_is_lighter_than_the_text():
    for background in (GUI.THEME["surface"], GUI.THEME["zebra"]):
        assert _contrast(GUI._GRID_COLOR, background) < _contrast(
            GUI.App.TEXT_COLOR, background
        )


def test_row_tags_alternate_zebra_backgrounds():
    assert GUI.App._row_tags(0) == ["odd"]
    assert GUI.App._row_tags(1) == ["even"]
    assert GUI.App._row_tags(2) == ["odd"]


def test_row_tags_only_set_background():
    for row_index in range(4):
        for tag in GUI.App._row_tags(row_index):
            assert _options_of(tag) == {"background"}


@pytest.fixture
def tree(tk_root):
    from tkinter import ttk

    widget = ttk.Treeview(tk_root)
    try:
        yield widget
    finally:
        widget.destroy()


class _TagHost:
    DIR_COLORS = GUI.App.DIR_COLORS

    def __init__(self):
        self._configure_row_tags = MethodType(GUI.App._configure_row_tags, self)


def _explicit_options(tree, tag, baseline):
    current = tree.tag_configure(tag)
    return {key for key in current if current[key] != baseline.get(key)}


def test_registered_tags_match_zebra_design(tree):
    host = _TagHost()
    host._configure_row_tags(tree)

    baseline = tree.tag_configure("__never_registered__")
    expected = {"odd", "even"}
    registered = {
        tag for tag in expected if _explicit_options(tree, tag, baseline)
    }
    assert registered == expected
    for tag in expected:
        assert _explicit_options(tree, tag, baseline) == {"background"}


def test_registered_tag_values(tree):
    host = _TagHost()
    host._configure_row_tags(tree)

    assert tree.tag_configure("odd")["background"] == GUI.THEME["surface"]
    assert tree.tag_configure("even")["background"] == GUI.THEME["zebra"]


def test_project_bar_column_is_fixed_width_tree_column(tk_root):
    from tkinter import ttk

    tree = ttk.Treeview(tk_root, show="tree headings")
    GUI.App._configure_project_bar_column(tree)

    show = str(tree.cget("show"))
    assert "tree" in show and "headings" in show
    assert str(tree.column("#0", "width")) == str(GUI.PROJECT_BAR_WIDTH)
    assert str(tree.column("#0", "stretch")) == "0"
    tree.destroy()
