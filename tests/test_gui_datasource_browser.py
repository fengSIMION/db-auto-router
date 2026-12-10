import sys

import pytest

sys.path.insert(0, "tools")

import manage_datasources_gui as GUI


def test_row_to_datasource_maps_all_fields():
    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "user", "demo_schema", 1, 0)

    ds = GUI.row_to_datasource(row, "secret")

    assert ds == {
        "db_code": "demo_db",
        "db_type": "mysql",
        "conn_url": "127.0.0.1:3306",
        "db_user": "user",
        "db_password": "secret",
        "db_schema": "demo_schema",
        "is_default": 1,
        "write_confirm": 0,
    }


@pytest.mark.parametrize(
    "dialect,expected",
    [
        ("mysql", "`order`"),
        ("postgres", '"order"'),
        ("gaussdb", '"order"'),
        ("oracle", '"order"'),
        ("dm", '"order"'),
    ],
)
def test_quote_browser_identifier(dialect, expected):
    assert GUI.quote_browser_identifier("order", dialect) == expected


def test_quote_browser_identifier_escapes_quote_characters():
    assert GUI.quote_browser_identifier("a`b", "mysql") == "`a``b`"
    assert GUI.quote_browser_identifier('a"b', "postgres") == '"a""b"'


def test_table_preview_sql_uses_dialect_quote_and_limit():
    assert GUI.table_preview_sql("order", "mysql") == "SELECT * FROM `order` LIMIT 100"
    assert GUI.table_preview_sql("order", "postgres") == 'SELECT * FROM "order" LIMIT 100'
    assert GUI.table_preview_sql("order", "oracle") == 'SELECT * FROM (SELECT * FROM "order") WHERE ROWNUM <= 100'
    assert GUI.table_preview_sql("order", "dm") == 'SELECT * FROM (SELECT * FROM "order") WHERE ROWNUM <= 100'


def test_execute_browser_read_only_runs_both_guards_before_engine(monkeypatch):
    calls = []

    monkeypatch.setattr(
        "db_auto_router.sqlguard.validate_read_only_sql",
        lambda sql: calls.append(("regex", sql)),
    )
    monkeypatch.setattr(
        "db_auto_router.astguard.validate_read_statement_ast",
        lambda sql, dialect: calls.append(("ast", sql, dialect)),
    )
    monkeypatch.setattr(
        "db_auto_router.readengine.execute_read_only_query",
        lambda sql, ds, db_code, max_rows=None, summarize=True: calls.append(
            ("engine", sql, ds, db_code, max_rows, summarize)
        ) or {"data": [], "total_rows": 0},
    )

    result = GUI.execute_browser_read_only(
        "SELECT 1", {"db_type": "mysql"}, "demo", max_rows=100, summarize=False
    )

    assert result == {"data": [], "total_rows": 0}
    assert calls == [
        ("regex", "SELECT 1"),
        ("ast", "SELECT 1", "mysql"),
        ("engine", "SELECT 1", {"db_type": "mysql"}, "demo", 100, False),
    ]


def test_execute_browser_read_only_blocks_write_before_engine(monkeypatch):
    engine_calls = []
    monkeypatch.setattr(
        "db_auto_router.readengine.execute_read_only_query",
        lambda *args, **kwargs: engine_calls.append((args, kwargs)),
    )

    with pytest.raises(PermissionError):
        GUI.execute_browser_read_only(
            "DELETE FROM demo", {"db_type": "mysql"}, "demo"
        )

    assert engine_calls == []


def test_browser_result_rows_handles_summary_and_normal_results():
    rows, columns = GUI.browser_result_rows({
        "summary": True,
        "columns": ["id"],
        "display_rows": [{"id": 1}],
        "total_rows": 10,
    })
    assert rows == [{"id": 1}]
    assert columns == ["id"]

    rows, columns = GUI.browser_result_rows({
        "data": [{"id": 1}, {"id": 2}],
        "total_rows": 2,
    })
    assert rows == [{"id": 1}, {"id": 2}]
    assert columns == ["id"]


def test_browser_result_rows_surfaces_engine_error_dict():
    with pytest.raises(RuntimeError, match="boom"):
        GUI.browser_result_rows({"error": "boom"})


def test_browser_request_gate_rejects_stale_results():
    gate = GUI._BrowserRequestGate()

    first = gate.next("tables")
    second = gate.next("tables")

    assert first != second
    assert gate.is_current("tables", first) is False
    assert gate.is_current("tables", second) is True


def test_browser_request_gate_keeps_keys_independent():
    gate = GUI._BrowserRequestGate()

    tables = gate.next("tables")
    query = gate.next("query")

    assert gate.is_current("tables", tables) is True
    assert gate.is_current("query", query) is True


def test_browser_window_constructs_without_database(monkeypatch, tk_root):
    loaded = []
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": loaded.append(keyword),
    )

    win = GUI.DataSourceBrowserWindow(
        tk_root,
        {
            "db_code": "demo",
            "db_type": "mysql",
            "conn_url": "127.0.0.1:3306",
            "db_schema": "",
        },
        "demo",
    )

    assert win.title() == "业务表信息"
    assert win.cget("bg").lower() == GUI.THEME["canvas"].lower()
    assert loaded == ["%"]
    assert win.table_tree["columns"] == ("__row__", "table_name", "table_comment")
    assert [win.notebook.tab(tab, "text") for tab in win.notebook.tabs()] == [
        "表结构",
        "索引",
        "数据预览",
    ]
    assert win._query_expanded is False
    assert str(win.query_box) not in {str(pane) for pane in win.right_body.panes()}
    assert win.query_toggle_btn.cget("text") == "展开查询"
    win.destroy()


def test_query_drawer_expands_and_collapses(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    tk_root.geometry("1200x800+0+0")
    tk_root.deiconify()
    tk_root.update()
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._toggle_query_drawer()
    win.update_idletasks()
    win.update()

    assert win._query_expanded is True
    assert str(win.query_box) in {str(pane) for pane in win.right_body.panes()}
    assert win.query_toggle_btn.cget("text") == "收起查询"
    assert win.query_box.winfo_ismapped()
    assert win.query_box.winfo_height() > 50
    assert win.query_tree.winfo_ismapped()
    assert win.query_tree.winfo_height() >= 80

    win._toggle_query_drawer()

    assert win._query_expanded is False
    assert str(win.query_box) not in {str(pane) for pane in win.right_body.panes()}
    assert win.query_toggle_btn.cget("text") == "展开查询"
    win.destroy()
    tk_root.withdraw()


def test_table_double_click_expands_query_drawer(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    win.table_tree.insert("", "end", iid="order", values=(1, "order", "orders"))
    win.table_tree.selection_set("order")
    win.table_tree.focus("order")

    win._on_table_double_click()

    assert win.sql_text.get("1.0", "end").strip() == "SELECT * FROM `order` LIMIT 100"
    assert win._query_expanded is True
    win.destroy()


def test_apply_tables_uses_chinese_headings(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    monkeypatch.setattr(win, "_load_table_details", lambda name: None)

    win._apply_tables({
        "data": [{"table_name": "users", "table_comment": "用户表"}],
    })

    assert win.table_tree.heading("table_name", "text") == "表名"
    assert win.table_tree.heading("table_comment", "text") == "注释"
    win.destroy()


def test_table_list_uses_result_renderer(monkeypatch, tk_root):
    """表列表与数据预览同一渲染：行号、斑马纹、内容自适应列宽。"""
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    monkeypatch.setattr(win, "_load_table_details", lambda name: None)

    win._apply_tables({
        "data": [
            {"table_name": "users", "table_comment": "用户表"},
            {"table_name": "orders", "table_comment": "x" * 500},
        ],
    })

    tree = win.table_tree
    assert str(tree["style"]) == GUI._RESULT_STYLE
    assert tree["columns"] == ("__row__", "table_name", "table_comment")
    items = tree.get_children()
    assert tree.set(items[0], "__row__") == "1"
    assert "odd" in tree.item(items[0], "tags")
    assert "even" in tree.item(items[1], "tags")
    assert str(tree.column("__row__", "stretch")) == "0"
    for col in ("table_name", "table_comment"):
        assert str(tree.column(col, "stretch")) == "1"
        assert 80 <= tree.column(col, "width") <= 360
    assert tree.column("table_comment", "width") == 360
    assert tree.column("table_name", "width") < 360
    win.destroy()


def test_apply_tables_auto_selects_first_row_and_loads_details(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    calls = []
    monkeypatch.setattr(win, "_load_table_details", lambda name: calls.append(name))

    win._apply_tables({
        "data": [
            {"table_name": "users", "table_comment": "用户表"},
            {"table_name": "orders", "table_comment": "订单表"},
        ],
    })

    first = win.table_tree.get_children()[0]
    assert win.table_tree.set(first, "table_name") == "users"
    assert win.table_tree.selection() == (first,)
    assert win.table_tree.focus() == first
    win.update()  # <<TreeviewSelect>> 经事件队列派发，泵一次再断言加载链路
    assert calls == ["users"]
    win.destroy()


def test_apply_tables_empty_result_selects_nothing(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    calls = []
    monkeypatch.setattr(win, "_load_table_details", lambda name: calls.append(name))

    win._apply_tables({"data": []})

    assert win.table_tree.get_children() == ()
    assert win.table_tree.selection() == ()
    assert calls == []
    win.destroy()


def test_browser_window_size_is_90_percent_of_master():
    class FakeMaster:
        def winfo_width(self):
            return 1000

        def winfo_height(self):
            return 700

        def winfo_reqwidth(self):
            return 1000

        def winfo_reqheight(self):
            return 700

    assert GUI.browser_window_size(FakeMaster()) == (900, 630)


def test_flatten_table_columns_returns_name_comment_and_type():
    rows = GUI.flatten_table_columns({
        "columns": [
            {"field": "id", "comment": "主键", "type": "bigint"},
            {"field": "name", "comment": "", "type": "varchar(64)"},
        ]
    })

    assert rows == [
        ("id", "主键", "bigint"),
        ("name", "", "varchar(64)"),
    ]


def test_flatten_table_indexes_returns_chinese_boolean_values():
    rows = GUI.flatten_table_indexes({
        "indexes": [
            {
                "index_name": "PRIMARY",
                "column_name": "id",
                "is_unique": 1,
                "is_primary": 1,
                "seq_in_index": 1,
                "index_type": "BTREE",
                "comment": "",
            },
            {
                "index_name": "idx_name",
                "column_name": "name",
                "is_unique": 0,
                "is_primary": 0,
                "seq_in_index": 1,
                "index_type": "BTREE",
                "comment": "姓名索引",
            },
        ]
    })

    assert rows == [
        ("PRIMARY", "id", "是", "是", 1, "BTREE", ""),
        ("idx_name", "name", "否", "否", 1, "BTREE", "姓名索引"),
    ]


def test_apply_schema_populates_structure_index_and_comment_map(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_schema({
        "columns": [
            {"field": "id", "comment": "主键", "type": "bigint"},
            {"field": "name", "comment": "姓名", "type": "varchar(64)"},
        ],
        "indexes": [
            {
                "index_name": "PRIMARY",
                "column_name": "id",
                "is_unique": 1,
                "is_primary": 1,
                "seq_in_index": 1,
                "index_type": "BTREE",
                "comment": "",
            }
        ],
        "constraints": [],
    })

    assert win.schema_tree["columns"] == ("__row__", "field", "comment", "type")
    assert win.schema_tree.heading("field", "text") == "字段名称"
    assert win.schema_tree.heading("comment", "text") == "注释"
    assert win.schema_tree.heading("type", "text") == "字段类型（长度）"
    assert win.index_tree["columns"] == (
        "__row__",
        "index_name",
        "column_name",
        "is_unique",
        "is_primary",
        "seq_in_index",
        "index_type",
        "comment",
    )
    assert win.index_tree.heading("index_name", "text") == "索引名称"
    assert win.index_tree.heading("seq_in_index", "text") == "列序号"
    win.destroy()


def test_apply_preview_uses_field_name_headers(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_preview({
        "data": [{"id": 1, "name": "Alice"}],
        "total_rows": 1,
        "execution_time_ms": 1,
    })

    assert win.preview_tree.heading("id", "text") == "id"
    assert win.preview_tree.heading("name", "text") == "name"
    assert win.preview_tree["columns"] == ("id", "name")
    win.destroy()


def test_apply_query_result_preserves_sql_alias(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_query_result({
        "data": [{"用户编号": 1}],
        "total_rows": 1,
        "execution_time_ms": 1,
    })

    assert win.query_tree.heading("用户编号", "text") == "用户编号"
    win.destroy()


def test_apply_query_result_empty_does_not_show_row_number(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_query_result({
        "data": [],
        "columns": ["id", "name"],
        "total_rows": 0,
        "execution_time_ms": 1,
    })

    assert win.query_tree["columns"] == ("id", "name")
    assert "__row__" not in win.query_tree["columns"]
    assert win.query_tree.get_children() == ()
    assert win.query_tree.heading("id", "text") == "id"
    assert win.query_tree.heading("name", "text") == "name"
    assert win.query_status.cget("text").startswith("0 行")
    win.destroy()


def test_apply_query_result_empty_without_columns_has_no_headings(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_query_result({
        "data": [],
        "total_rows": 0,
        "execution_time_ms": 1,
    })

    assert not win.query_tree["columns"]
    assert win.query_tree.get_children() == ()
    win.destroy()


def test_result_tree_has_row_numbers_zebra_tags_and_null_text(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    GUI._populate_result_tree(
        win.preview_tree,
        ("id", "name"),
        [{"id": 1, "name": "Alice"}, {"id": 2, "name": None}],
        headings={"id": "主键", "name": "姓名"},
    )

    items = win.preview_tree.get_children()
    assert win.preview_tree["columns"] == ("__row__", "id", "name")
    assert win.preview_tree.heading("__row__", "text") == "序号"
    assert win.preview_tree.set(items[0], "__row__") == "1"
    assert win.preview_tree.set(items[1], "__row__") == "2"
    assert "odd" in win.preview_tree.item(items[0], "tags")
    assert "even" in win.preview_tree.item(items[1], "tags")
    assert win.preview_tree.set(items[1], "name") == "NULL"
    assert "null" in win.preview_tree.item(items[1], "tags")
    win.destroy()


def test_result_tree_auto_width_and_numeric_alignment(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    GUI._populate_result_tree(
        win.preview_tree,
        ("id", "name"),
        [{"id": 1, "name": "x" * 500}],
    )

    assert str(win.preview_tree.column("id", "anchor")) == "e"
    assert str(win.preview_tree.column("name", "anchor")) == "w"
    assert 80 <= win.preview_tree.column("name", "width") <= 360
    assert str(win.preview_tree.column("id", "stretch")) == "1"
    assert str(win.preview_tree.column("name", "stretch")) == "1"
    assert str(win.preview_tree.column("__row__", "stretch")) == "0"
    win.destroy()


def _result_style_layout_names(style):
    out = []

    def walk(layout):
        for entry in layout:
            name, opts = entry if isinstance(entry, tuple) else (entry, {})
            out.append(name)
            walk(opts.get("children", []))

    walk(style.layout(GUI._RESULT_STYLE + ".Item"))
    return out


def test_result_tree_has_row_separator_lines(monkeypatch, tk_root):
    """斑马纹之外还要有真的行分隔线：复用主窗口格栅元素，画在文字下层。"""
    from tkinter import ttk

    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    GUI._populate_result_tree(
        win.preview_tree, ("id",), [{"id": 1}, {"id": 2}]
    )

    style = ttk.Style(win.preview_tree)
    names = _result_style_layout_names(style)
    assert "Grid.hline" in names, f"结果表没有行分隔线: {names}"
    assert "Grid.vline" in names, f"结果表没有列分隔线: {names}"
    assert names.index("Grid.hline") < names.index("Treeitem.text")
    assert names.index("Grid.vline") < names.index("Treeitem.text")
    assert len(win._grid_images) == 2, "格栅图片必须由窗口持有，防 GC 后线消失"
    heading_names = []

    def walk(layout):
        for entry in layout:
            name, opts = entry if isinstance(entry, tuple) else (entry, {})
            heading_names.append(name)
            walk(opts.get("children", []))

    walk(style.layout(GUI._RESULT_STYLE + ".heading"))
    assert "Grid.vline" in heading_names, "表头没有列线，格栅只有下半截"
    win.destroy()


def test_schema_and_index_trees_use_result_renderer(monkeypatch, tk_root):
    """表结构/索引与数据预览同一渲染：行号、斑马纹、行分隔线、内容自适应列宽。"""
    from tkinter import ttk

    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_schema({
        "columns": [
            {"field": "id", "comment": "主键", "type": "bigint"},
            {"field": "remark", "comment": "x" * 500, "type": "varchar(64)"},
        ],
        "indexes": [
            {
                "index_name": "PRIMARY",
                "column_name": "id",
                "is_unique": 1,
                "is_primary": 1,
                "seq_in_index": 1,
                "index_type": "BTREE",
                "comment": "",
            }
        ],
    })

    style = ttk.Style(win.schema_tree)
    names = _result_style_layout_names(style)
    for tree, columns in (
        (win.schema_tree, ("__row__", "field", "comment", "type")),
        (win.index_tree, ("__row__", "index_name", "column_name", "is_unique",
                          "is_primary", "seq_in_index", "index_type", "comment")),
    ):
        assert str(tree["style"]) == GUI._RESULT_STYLE
        assert tree["columns"] == columns
        items = tree.get_children()
        assert tree.set(items[0], "__row__") == "1"
        assert "odd" in tree.item(items[0], "tags")
        assert "Grid.hline" in names and "Grid.vline" in names
        assert str(tree.column("__row__", "stretch")) == "0"
        for col in columns[1:]:
            assert str(tree.column(col, "stretch")) == "1"
            width = tree.column(col, "width")
            assert 80 <= width <= 360, f"{col} 列宽 {width} 未按内容自适应"
    assert win.schema_tree.column("comment", "width") == 360
    assert win.schema_tree.column("field", "width") < 360
    assert str(win.index_tree.column("seq_in_index", "anchor")) == "e"
    win.destroy()


def test_result_tree_uses_readable_zebra_style(monkeypatch, tk_root):
    from tkinter import ttk

    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    GUI._populate_result_tree(
        win.preview_tree,
        ("id", "name"),
        [{"id": 1, "name": "Alice"}, {"id": 2, "name": None}],
    )

    assert str(win.preview_tree["style"]) == GUI._RESULT_STYLE
    assert ttk.Style(win.preview_tree).lookup(GUI._RESULT_STYLE, "rowheight") == 30
    assert str(win.preview_tree.tag_configure("even", "background")).lower() == "#f8fafc"
    assert str(win.preview_tree.tag_configure("null", "foreground")).lower() == "#64748b"
    win.destroy()


def test_query_result_uses_result_tree_renderer(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )

    win._apply_query_result({
        "data": [{"用户编号": 1}],
        "total_rows": 1,
        "execution_time_ms": 1,
    })

    assert win.query_tree["columns"] == ("__row__", "用户编号")
    item = win.query_tree.get_children()[0]
    assert win.query_tree.set(item, "__row__") == "1"
    assert win.query_tree.heading("用户编号", "text") == "用户编号"
    win.destroy()


def test_load_table_details_starts_schema_and_preview_tasks(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    calls = []
    monkeypatch.setattr(
        win,
        "_run_browser_task",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    win._load_table_details("order")

    assert [call[0][0] for call in calls] == ["schema:order", "preview:order"]
    win.destroy()


def test_table_double_click_fills_preview_sql(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    win.table_tree.insert("", "end", iid="order", values=(1, "order", "orders"))
    win.table_tree.selection_set("order")
    win.table_tree.focus("order")

    win._on_table_double_click()

    assert win.sql_text.get("1.0", "end").strip() == "SELECT * FROM `order` LIMIT 100"
    win.destroy()


def test_execute_query_uses_read_only_wrapper(monkeypatch, tk_root):
    monkeypatch.setattr(
        GUI.DataSourceBrowserWindow,
        "_load_tables",
        lambda self, keyword="%": None,
    )
    win = GUI.DataSourceBrowserWindow(
        tk_root, {"db_type": "mysql", "conn_url": "127.0.0.1:3306"}, "demo"
    )
    win.sql_text.delete("1.0", "end")
    win.sql_text.insert("1.0", "SELECT 1")
    captured = {}

    def fake_task(key, fn, on_success, on_error, **kwargs):
        captured["key"] = key
        captured["result"] = fn()

    monkeypatch.setattr(win, "_run_browser_task", fake_task)
    monkeypatch.setattr(
        GUI,
        "execute_browser_read_only",
        lambda sql, ds, db_code, max_rows=None, summarize=True: {
            "data": [{"value": 1}],
            "total_rows": 1,
            "execution_time_ms": 1,
        },
    )

    win._on_execute_query()

    assert captured["key"] == "query"
    assert captured["result"]["total_rows"] == 1
    win.destroy()


def test_main_double_click_binding_targets_browse():
    from pathlib import Path

    source = Path("tools/manage_datasources_gui.py").read_text(encoding="utf-8")

    assert 'self.tree.bind("<Double-1>", lambda e: self.on_browse())' in source
    assert 'self.tree.bind("<Double-1>", lambda e: self.on_edit())' not in source


def test_app_on_browse_builds_datasource_and_opens_window(monkeypatch):
    from types import SimpleNamespace

    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "user", "", 1, 1)
    opened = []

    class FakeBrowser:
        def __init__(self, master, ds, db_code):
            opened.append((master, ds, db_code))

    monkeypatch.setattr(GUI, "DataSourceBrowserWindow", FakeBrowser)

    class FakeApp:
        backend = SimpleNamespace(fetch_pwd=lambda _dir, _code: "secret")

        def _sel(self):
            return row

    fake_app = FakeApp()
    GUI.App.on_browse(fake_app)

    assert opened == [(
        fake_app,
        {
            "db_code": "demo_db",
            "db_type": "mysql",
            "conn_url": "127.0.0.1:3306",
            "db_user": "user",
            "db_password": "secret",
            "db_schema": "",
            "is_default": 1,
            "write_confirm": 1,
        },
        "demo_db",
    )]


def test_app_on_add_shows_success_prompt(monkeypatch):
    from types import SimpleNamespace

    events = []
    saved = []

    class FakeDialog:
        def __init__(self, master, title, backend, vals):
            self.result = {"code": "demo_db", "url": "127.0.0.1:3306", "user": "root"}

    def save_row(key, vals):
        saved.append((key, vals))
        return True, "ok"

    backend = SimpleNamespace(
        save_row=save_row,
        bump_version=lambda: events.append("bump"),
    )
    app = SimpleNamespace(
        backend=backend,
        reload=lambda: events.append("reload"),
    )
    monkeypatch.setattr(GUI, "RecordDialog", FakeDialog)
    monkeypatch.setattr(
        GUI.messagebox,
        "showinfo",
        lambda title, message, parent: events.append(("info", title, message, parent)),
    )

    GUI.App.on_add(app)

    assert saved[0][0] is None
    assert saved[0][1]["code"] == "demo_db"
    assert [event for event in events if event in ("bump", "reload")] == ["bump", "reload"]
    infos = [event for event in events if isinstance(event, tuple) and event[0] == "info"]
    assert len(infos) == 1
    assert infos[0][1] == "添加成功"
    assert infos[0][3] is app


def test_app_on_edit_shows_success_prompt(monkeypatch):
    from types import SimpleNamespace

    events = []
    saved = []
    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "root", "", 1, 1)

    class FakeDialog:
        def __init__(self, master, title, backend, vals):
            self.result = {"code": "demo_db", "url": "127.0.0.1:3307", "user": "root"}

    def save_row(key, vals):
        saved.append((key, vals))
        return True, "ok"

    backend = SimpleNamespace(
        fetch_pwd=lambda _dir, _code: "secret",
        save_row=save_row,
        bump_version=lambda: events.append("bump"),
    )
    app = SimpleNamespace(
        backend=backend,
        _sel=lambda: row,
        reload=lambda: events.append("reload"),
    )
    monkeypatch.setattr(GUI, "RecordDialog", FakeDialog)
    monkeypatch.setattr(
        GUI.messagebox,
        "showinfo",
        lambda title, message, parent: events.append(("info", title, message, parent)),
    )

    GUI.App.on_edit(app)

    assert saved[0][0] == ("D:/work", "demo_db")
    assert saved[0][1]["url"] == "127.0.0.1:3307"
    assert [event for event in events if event in ("bump", "reload")] == ["bump", "reload"]
    infos = [event for event in events if isinstance(event, tuple) and event[0] == "info"]
    assert len(infos) == 1
    assert infos[0][1] == "修改成功"
    assert infos[0][3] is app


def test_app_on_add_failure_does_not_show_success_prompt(monkeypatch):
    from types import SimpleNamespace

    results = iter([
        {"code": "demo_db", "url": "127.0.0.1:3306", "user": "root"},
        None,
    ])
    infos = []
    errors = []

    class FakeDialog:
        def __init__(self, master, title, backend, vals):
            self.result = next(results)

    app = SimpleNamespace(
        backend=SimpleNamespace(save_row=lambda _key, _vals: (False, "duplicate")),
        reload=lambda: None,
    )
    monkeypatch.setattr(GUI, "RecordDialog", FakeDialog)
    monkeypatch.setattr(
        GUI.messagebox,
        "showinfo",
        lambda title, message, parent: infos.append((title, message, parent)),
    )
    monkeypatch.setattr(
        GUI.messagebox,
        "showerror",
        lambda title, message, parent: errors.append((title, message, parent)),
    )

    GUI.App.on_add(app)

    assert infos == []
    assert errors == [("添加失败", "duplicate", app)]


def test_app_on_edit_failure_does_not_show_success_prompt(monkeypatch):
    from types import SimpleNamespace

    results = iter([
        {"code": "demo_db", "url": "127.0.0.1:3307", "user": "root"},
        None,
    ])
    infos = []
    errors = []
    row = ("D:/work", "Demo", "demo_db", "mysql", "127.0.0.1:3306",
           "root", "", 1, 1)

    class FakeDialog:
        def __init__(self, master, title, backend, vals):
            self.result = next(results)

    backend = SimpleNamespace(
        fetch_pwd=lambda _dir, _code: "secret",
        save_row=lambda _key, _vals: (False, "duplicate"),
    )
    app = SimpleNamespace(
        backend=backend,
        _sel=lambda: row,
        reload=lambda: None,
    )
    monkeypatch.setattr(GUI, "RecordDialog", FakeDialog)
    monkeypatch.setattr(
        GUI.messagebox,
        "showinfo",
        lambda title, message, parent: infos.append((title, message, parent)),
    )
    monkeypatch.setattr(
        GUI.messagebox,
        "showerror",
        lambda title, message, parent: errors.append((title, message, parent)),
    )

    GUI.App.on_edit(app)

    assert infos == []
    assert errors == [("保存失败", "duplicate", app)]
