import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import manage_datasources_gui as GUI


def test_theme_tokens_match_approved_design():
    assert GUI.THEME["primary"] == "#2563EB"
    assert GUI.THEME["primary_hover"] == "#1D4ED8"
    assert GUI.THEME["canvas"] == "#F3F6FA"
    assert GUI.THEME["surface"] == "#FFFFFF"
    assert GUI.THEME["surface_alt"] == "#F8FAFC"
    assert GUI.THEME["heading"] == "#F1F5F9"
    assert GUI.THEME["zebra"] == "#F8FAFC"
    assert GUI.THEME["text"] == "#1F2937"
    assert GUI.THEME["muted"] == "#64748B"
    assert GUI.THEME["border"] == "#D8DEE9"
    assert GUI.THEME["danger"] == "#B91C1C"
    assert GUI.THEME["success"] == "#059669"


def test_theme_font_and_metrics_match_approved_design():
    assert GUI.FONT_FAMILY == "Microsoft YaHei UI"
    assert GUI.FONT_SIZE == 10
    assert GUI.MAIN_ROW_HEIGHT == 32
    assert GUI.RESULT_ROW_HEIGHT == 30
    assert GUI.PROJECT_BAR_WIDTH == 8
    assert GUI.PROJECT_BAR_HEIGHT == 22


def test_configure_theme_sets_primary_and_surface_styles(tk_root):
    from tkinter import ttk

    style = ttk.Style(tk_root)
    GUI._configure_theme(style)

    assert style.lookup("Primary.TButton", "background").lower() == "#2563eb"
    assert style.lookup("Primary.TButton", "foreground").lower() == "#ffffff"
    assert style.lookup("Treeview", "rowheight") == GUI.MAIN_ROW_HEIGHT
    assert style.lookup("Treeview.Heading", "background").lower() == "#f1f5f9"
    assert GUI.THEME["primary"].lower() in str(style.map("Treeview", "background")).lower()


def test_project_bar_images_have_expected_size_and_colors(tk_root):
    images = GUI._project_bar_images(tk_root, GUI.App.DIR_COLORS)

    assert len(images) == len(GUI.App.DIR_COLORS)
    assert images[0].width() == GUI.PROJECT_BAR_WIDTH
    assert images[0].height() == GUI.PROJECT_BAR_HEIGHT
    assert GUI.App.DIR_COLORS[0] == "#3B82F6"
    assert images[0].get(0, 0) == tuple(
        int(GUI.App.DIR_COLORS[0][i:i + 2], 16) for i in (1, 3, 5)
    )


def test_rounded_button_has_rounded_shape_and_invokes_command(tk_root):
    import tkinter as tk

    calls = []
    parent = tk.Frame(tk_root, bg=GUI.THEME["surface"])
    button = GUI.RoundedButton(
        parent,
        text="添加",
        command=lambda: calls.append("clicked"),
        variant="primary",
        width=6,
    )
    button.update_idletasks()

    assert button.radius == 7
    assert button.variant == "primary"
    assert button.cget("text") == "添加"
    assert button.find_withtag("shape")
    button.invoke()
    assert calls == ["clicked"]

    button.configure(state="disabled")
    assert button.cget("state") == "disabled"
    button.invoke()
    assert calls == ["clicked"]
    button.destroy()
    parent.destroy()


def test_record_dialog_uses_theme_surface_and_primary_button(monkeypatch, tk_root):
    from types import SimpleNamespace

    backend = SimpleNamespace(
        kind="sqlite",
        desc_short="datasources.db",
        desc_color=GUI.THEME["primary"],
        has_write_confirm=lambda: True,
    )
    monkeypatch.setattr(GUI.RecordDialog, "wait_window", lambda self: None)
    monkeypatch.setattr(GUI, "_target_work_area", lambda master=None: (0, 0, 1200, 750))
    dlg = GUI.RecordDialog(tk_root, "添加数据源", backend)

    assert dlg.cget("bg").lower() == GUI.THEME["canvas"].lower()
    assert dlg.winfo_reqheight() <= int(750 * 0.9), "弹窗内容高度超过工作区 90%"

    def buttons(widget):
        for child in widget.winfo_children():
            if isinstance(child, GUI.RoundedButton):
                yield child
            yield from buttons(child)

    ok_buttons = [
        button for button in buttons(dlg) if button.cget("text") == "确定"
    ]
    assert len(ok_buttons) == 1
    assert ok_buttons[0].variant == "primary"
    dlg.update_idletasks()
    assert (
        ok_buttons[0].winfo_rooty() + ok_buttons[0].winfo_height()
        <= dlg.winfo_rooty() + dlg.winfo_height()
    ), "确定按钮被弹窗底部裁切"
    dlg.destroy()
