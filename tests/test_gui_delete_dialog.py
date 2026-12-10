import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import manage_datasources_gui as GUI


def test_delete_dialog_shows_safe_fields_without_address(monkeypatch, tk_root):
    monkeypatch.setattr(GUI.DeleteConfirmDialog, "wait_window", lambda self: None)
    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "root", "", 1, 1)
    dlg = GUI.DeleteConfirmDialog(tk_root, row, "SQLite 数据库：datasources.db")

    text = dlg.info_label.cget("text")
    assert "Demo" in text
    assert "demo_db" in text
    assert "D:/work" in text
    assert "127.0.0.1" not in text
    assert dlg.result is False
    dlg._confirm()
    assert dlg.result is True
    dlg.destroy()
