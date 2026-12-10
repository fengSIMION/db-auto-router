# -*- coding: utf-8 -*-
"""数据源维护可视化小工具（v5.0 双后端版）

用法：python tools/manage_datasources_gui.py 或双击 start_datasource_manager.bat
可加参数强制后端：--backend sqlite 或 --backend mysql（默认跟随 .env 的 MCP_CONFIG_MODE）

v4.9 变更：
- 「目录」列改名「工作空间」：列头、编辑弹窗字段标签、提示与复选框统一口径。
  原列头叫「目录」而弹窗字段叫「工作目录」，同一样东西两个名字；且数据库建表
  注释里这一列的说明本来就是「工作空间(*或空=任意目录兜底)」（datasources.py
  的 DDL），workspace.py 也围绕「工作空间」展开——它说明的是这个目录的职责
  （按它选数据源），不只是个目录。内部标识符（_dir_key/_dir_colors/
  _shorten_dir）不动，它们对应的是库表字段 dir_path
- 视觉通道各司其职（本次可读性改造的最终形态，三个通道互不兼职）：
    项目色条（DIR_COLORS 第 i 个） = 哪个项目
    斑马纹 / 格栅线              = 行与行的边界
    字色（TEXT_COLOR）           = 统一深色，不携带分组信息
  项目色从整行底色改为最左侧窄色条，避免削弱斑马纹和文字对比度。
- 可读性三连降噪（"说不上来但就是不好读"的三个可量化根因）：
  1) 字色不再跟目录走，统一 TEXT_COLOR 中性深灰。同色系深字压同色系浅底实测只有
     2.28~3.11:1，低于 WCAG AA 正文的 4.5:1，且每行字色都在变、都发灰发淡，
     眼睛找不到落点；换成中性深字后 4.74~5.09:1 全部达标，分组差异交给底色色相差
  2) 取消默认数据源整行加粗。真实配置里 68% 的行都是默认，标记满场等于没有标记，
     只是把整表压得更沉；默认身份看「默认」列的 ✓
  3) 工作空间列中段省略（_shorten_dir）：D 盘 16 条路径有 23 字符共同前缀、占最长
     路径的 37%，每行开头一多半都一样、差异全挤在末尾。改为只留首尾各两段，中间换 …
     （D:\\workspace\\…\\platform\\sample_service），首尾正是最有信息量的部分
- 列表加格栅线（行线 + 列线），配合斑马纹提升行边界可读性；项目分组由左侧色条承担。
  ttk 不提供格栅选项，实现是往 item layout 里加 image 元素（_install_grid_style）：
  横向 8x1、纵向 1x64 的纯色图靠平铺铺满整行整列，表头也补了纵线。
  老 Tk 装不上时安静退回无格栅，窗口照常起。回归见 tests/test_gui_grid_lines.py。
- 修复「重置列宽后长目录路径仍被切掉最后一个字」：列宽内容实测原来对所有行都用
  常规字体（_f_cell）量，而默认数据源整行加粗（default_row tag → _f_bold），
  粗体比常规宽约 5%——真实配置里 63 字符的目录路径常规量 542px、粗体量 571px，
  列宽按 542+pad 给到 567px，粗体渲染要 573px，末尾一个字符被切；「重置列宽」
  每次重算都少算同一笔，所以现象是"重置了还是遮挡"。现改为按每一行**实际渲染的
  字体**量（_bold 与 _display 逐行对齐，同在 _apply_rows 一个循环里追加），
  回归见 tests/test_gui_col_widths.py
- 窗口标题 / 弹窗横幅 / 状态栏改显示短描述（新增 backend.desc_short）：
  SQLite 只显示「SQLite 数据库：datasources.db」，不再顶一长条全路径——标题栏和
  横幅是单行标签，全路径只会被截断。全路径 desc 原样留给诊断类弹窗（读取失败、
  无法连接、一键初始化询问、刷新完成、删除确认），那些会换行，路径越完整越容易
  定位"连的到底是哪个库"
- 保存前预检两条规则，命中就拒绝保存并把原因说清楚（GUI 与 CLI 共用同一份实现，
  见 db_auto_router.datasources.check_datasource_conflict）：
    1) 同一工作目录下，数据库名称不能重复
    2) 同一目录只能有一个默认数据源
  第 2 条以前完全没有校验，而 MCP 取默认的口径是 is_default DESC, db_code——
  多个默认时字母序第一个胜出，用户在 B 上勾"设为默认"、界面也打了勾，实际生效的
  却是 A，且不报错。数据库主键继续兜底并发/外部改库的场景
- 命令行 template 子命令：示例行原本写死 is_default=1，'*' 目录已有默认时会插出
  同一目录两个默认；撞了自动退成非默认并说明

v4.8 变更：
- 列表不再展示 Schema/Owner 列：它对绝大多数 MySQL 数据源是空值，却常年占着
  一列的宽度。字段本身不动，「编辑」弹窗里照样能改（PG/GaussDB/Oracle/达梦才填）
- 列宽改为「内容自适应」：按当前数据实测每一列的文本像素宽，窗口多余空间再按
  权重分给可伸缩列；窗口不够时由水平滚动条兜底，不再把列挤成看不见
- 修复「拖不动列宽」：旧实现在每次 <Configure> 里把按权重算好的宽度强写回每一列，
  用户手工拖出来的宽度会被下一次事件抹掉。现在手工拖过的列会被记住，不再自动改，
  点「重置列宽」可恢复自适应
- 新增「复制」按钮：复制选中数据源，工作目录名后加 _copy（数据库名称不变）——
  副本是"给另一个目录用的同一套连接参数"
- 同目录同色：列表按 dir_path 排序，同项目的数据源本就挨在一起，背景与字色同一
  色系就是同一个项目分组，一眼看出哪几条属于同一个项目；默认数据源整行加粗。
  审核状态（是否免人工审核）只看「审核」列的文字，不给整行上色。只有一个目录时
  背景没有区分意义，退回原来的隔行浅蓝
- 修复「编辑/复制弹窗里长路径看不全」：所有输入框原为固定 width=30，一条 63 字符的
  目录路径有一半以上挡在框外。改为按当前取值实测像素宽设定（封顶 72 字符），
  弹窗整体仍受 90% 屏宽上限约束

v4.7 变更（小白向）：
- 底部状态栏「共 N 条」行尾展示 MCP 版本号
- mysql 模式启动时若配置库缺 mcp_datasource_config 表（或缺 mcp 库本身）：
  弹框询问是否一键初始化——选「是」则幂等建库建表（CREATE IF NOT EXISTS，
  绝不 DROP，既有数据原样不动），再自动重载；选「否」提示手动执行
  docs/mysql_config.sql。连不上与"表没建"从此分开提示，不再一律报"无法连接"

v4.2 变更：
- 双后端直写：GUI 编辑的永远是「MCP 正在读的那个配置库」——
  .env 为 mysql 模式时直接编辑 MySQL 配置库，sqlite 模式编辑 datasources.db
- 添加/编辑弹窗顶部标注当前写入目标（MySQL 配置库 / SQLite 文件）
- 写完 MySQL 配置库自动 bump 版本号（mcp_config_meta），MCP 下一次查询秒级感知；
  写 SQLite 靠文件 mtime，MCP 同样秒级感知
- 「刷新」按钮升级为「刷新数据源」：重读列表并显示当前后端与变更指纹
"""

__author__ = "fengkeju"
import argparse
import os
import subprocess
import sys
import sqlite3
import threading
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent   # 项目根（tools/ 的上一级）
sys.path.insert(0, str(BASE_DIR))

try:
    from dotenv import load_dotenv
    if (BASE_DIR / ".env").exists():
        load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

from db_auto_router import config as cfg  # noqa: E402
# datasources / directconn 故意不放在模块顶层导入：datasources → workspace → asyncio
# （连带 ssl / pywin32）实测约 210ms，directconn 约 150ms，而启动路径只用得到 cfg。
# 改为首次使用时惰性导入（下面各用点处 from ... import ...）——窗口因此不必等它们，
# 这笔钱挪到后台线程的数据加载里付，用户先看到窗口。
import tkinter as tk  # noqa: E402
from tkinter import ttk, messagebox  # noqa: E402
from tkinter import font as tkfont  # noqa: E402  列宽内容实测：measure 文本像素宽
from windows_single_instance import claim_or_restore  # noqa: E402
from db_auto_router.configbackend import SqliteBackend, MysqlBackend, get_backend  # noqa: E402
from db_auto_router.console import (  # noqa: E402
    PIP_PKGS,
    MissingDriverError,
    install_driver,
    test_conn,
    row_to_datasource,
    quote_browser_identifier,
    table_preview_sql,
    execute_browser_read_only,
    browser_result_rows,
    flatten_table_columns,
    flatten_table_indexes,
)

VALID_TYPES = ("mysql", "dm", "postgres", "gaussdb", "oracle")
THEME = {
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "canvas": "#F3F6FA",
    "surface": "#FFFFFF",
    "surface_alt": "#F8FAFC",
    "heading": "#F1F5F9",
    "zebra": "#F8FAFC",
    "text": "#1F2937",
    "muted": "#64748B",
    "border": "#D8DEE9",
    "danger": "#B91C1C",
    "success": "#059669",
}

FONT_FAMILY = "Microsoft YaHei UI"
FONT_SIZE = 10
MAIN_ROW_HEIGHT = 32
RESULT_ROW_HEIGHT = 30
PROJECT_BAR_WIDTH = 8
PROJECT_BAR_HEIGHT = 22


def _configure_theme(style):
    style.theme_use("clam")
    style.configure("TFrame", background=THEME["canvas"])
    style.configure(
        "TButton",
        font=(FONT_FAMILY, FONT_SIZE),
        padding=(10, 6),
        background=THEME["surface"],
        foreground=THEME["text"],
        borderwidth=1,
        relief="solid",
    )
    style.configure(
        "Primary.TButton",
        font=(FONT_FAMILY, FONT_SIZE, "bold"),
        padding=(10, 6),
        background=THEME["primary"],
        foreground="#FFFFFF",
        borderwidth=1,
        relief="solid",
    )
    style.map(
        "Primary.TButton",
        background=[("pressed", THEME["primary_hover"]), ("active", THEME["primary_hover"])],
    )
    style.configure(
        "Danger.TButton",
        font=(FONT_FAMILY, FONT_SIZE),
        padding=(10, 6),
        background=THEME["surface"],
        foreground=THEME["danger"],
        borderwidth=1,
        relief="solid",
    )
    style.configure(
        "TEntry",
        font=(FONT_FAMILY, FONT_SIZE),
        fieldbackground=THEME["surface"],
        foreground=THEME["text"],
        borderwidth=1,
        relief="solid",
        padding=(6, 3),
    )
    style.configure(
        "TCombobox",
        font=(FONT_FAMILY, FONT_SIZE),
        fieldbackground=THEME["surface"],
        foreground=THEME["text"],
        padding=(6, 3),
    )
    style.configure(
        "TCheckbutton",
        font=(FONT_FAMILY, FONT_SIZE),
        background=THEME["surface"],
        foreground=THEME["text"],
    )
    style.configure("TNotebook", background=THEME["canvas"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        font=(FONT_FAMILY, FONT_SIZE),
        padding=(12, 6),
        background=THEME["surface_alt"],
        foreground=THEME["muted"],
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", THEME["primary"])],
        foreground=[("selected", "#FFFFFF")],
    )
    style.configure(
        "Treeview",
        rowheight=MAIN_ROW_HEIGHT,
        font=(FONT_FAMILY, FONT_SIZE),
        background=THEME["surface"],
        fieldbackground=THEME["surface"],
        foreground=THEME["text"],
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        font=(FONT_FAMILY, FONT_SIZE, "bold"),
        background=THEME["heading"],
        foreground=THEME["text"],
        relief="flat",
        padding=(6, 8),
    )
    style.map(
        "Treeview",
        background=[("selected", THEME["primary"])],
        foreground=[("selected", "#FFFFFF")],
    )
    style.configure(
        "Status.TLabel",
        font=(FONT_FAMILY, 9),
        background=THEME["surface_alt"],
        foreground=THEME["muted"],
        padding=(12, 8),
    )


def _card(parent, padding=8):
    return tk.Frame(
        parent,
        bg=THEME["surface"],
        highlightbackground=THEME["border"],
        highlightthickness=1,
        bd=0,
        padx=padding,
        pady=padding,
    )


def _project_bar_images(master, colors):
    images = []
    for color in colors:
        image = tk.PhotoImage(master=master, width=PROJECT_BAR_WIDTH, height=PROJECT_BAR_HEIGHT)
        image.put("{" + color + "}", to=(0, 0, PROJECT_BAR_WIDTH, PROJECT_BAR_HEIGHT))
        images.append(image)
    return tuple(images)


class RoundedButton(tk.Canvas):
    """轻量圆角按钮：Tk/ttk 原生按钮在 Windows 上无法呈现圆角。"""

    def __init__(self, master, text="", command=None, variant="secondary",
                 width=None, height=34, radius=7, font=None, **kwargs):
        self._text = text
        self._command = command
        self.variant = variant
        self.radius = radius
        self._state = "normal"
        self._hover = False
        self._pressed = False
        self._focused = False
        self._font = tkfont.Font(
            font=font or (
                FONT_FAMILY,
                FONT_SIZE,
                "bold" if variant == "primary" else "normal",
            )
        )
        char_width = self._font.measure("0") or 8
        pixel_width = (
            int(width * char_width + 28)
            if isinstance(width, int)
            else int(self._font.measure(text) + 32)
        )
        try:
            background = master.cget("background")
        except tk.TclError:
            background = THEME["surface"]
        super().__init__(
            master,
            width=pixel_width,
            height=height,
            bg=background or THEME["surface"],
            highlightthickness=0,
            bd=0,
            takefocus=True,
            cursor="hand2",
            **kwargs,
        )
        self._draw()
        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda _event: self.invoke())
        self.bind("<space>", lambda _event: self.invoke())
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)

    def _palette(self):
        if self._state == "disabled":
            return "#F1F5F9", "#94A3B8", "#E2E8F0"
        if self.variant == "primary":
            fill = THEME["primary_hover"] if self._hover or self._pressed else THEME["primary"]
            return fill, "#FFFFFF", fill
        if self.variant == "danger":
            fill = "#FEF2F2" if self._hover or self._pressed else THEME["surface"]
            border = "#FECACA" if self._hover or self._pressed else THEME["border"]
            return fill, THEME["danger"], border
        fill = "#F1F5F9" if self._pressed else (
            THEME["surface_alt"] if self._hover else THEME["surface"]
        )
        return fill, THEME["text"], THEME["border"]

    def _draw(self):
        self.delete("all")
        width = max(self.winfo_width(), int(self.cget("width")))
        height = max(self.winfo_height(), int(self.cget("height")))
        radius = min(self.radius, height // 2, width // 2)
        fill, foreground, border = self._palette()
        points = [
            (radius, 1), (width - radius, 1),
            (width - 1, radius), (width - 1, height - radius),
            (width - radius, height - 1), (radius, height - 1),
            (1, height - radius), (1, radius),
        ]
        self.create_polygon(
            points,
            fill=fill,
            outline=THEME["primary"] if self._focused else border,
            width=2 if self._focused else 1,
            smooth=True,
            splinesteps=12,
            tags=("shape",),
        )
        self.create_text(
            width / 2,
            height / 2,
            text=self._text,
            fill=foreground,
            font=self._font,
        )

    def _on_enter(self, _event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if self._state == "disabled":
            return
        self._pressed = True
        self.focus_set()
        self._draw()

    def _on_release(self, _event=None):
        if self._state == "disabled" or not self._pressed:
            return
        self._pressed = False
        self._draw()
        self.invoke()

    def _on_focus_in(self, _event=None):
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event=None):
        self._focused = False
        self._draw()

    def invoke(self):
        if self._state == "disabled" or self._command is None:
            return None
        return self._command()

    def configure(self, **kwargs):
        if "text" in kwargs:
            self._text = kwargs.pop("text")
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "state" in kwargs:
            self._state = str(kwargs.pop("state"))
        if "variant" in kwargs:
            self.variant = kwargs.pop("variant")
        if "width" in kwargs:
            char_width = self._font.measure("0") or 8
            super().configure(width=int(kwargs.pop("width") * char_width + 28))
        if kwargs:
            super().configure(**kwargs)
        self._draw()
        return self

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "command":
            return self._command
        if key == "variant":
            return self.variant
        return super().cget(key)


def browser_window_size(master):
    """返回主窗口当前尺寸的 90%，尚未布局时使用请求尺寸。"""
    width = master.winfo_width() or master.winfo_reqwidth()
    height = master.winfo_height() or master.winfo_reqheight()
    return max(1, int(width * 0.9)), max(1, int(height * 0.9))


_RESULT_STYLE = "Result.Treeview"


def _install_result_grid_style(style, master):
    """给预览/查询/表结构/索引共用的结果样式装行分隔线 + 列线。

    复用 _install_grid_style 的格栅元素（Grid.hline/Grid.vline），layout 单独
    派生到 _RESULT_STYLE 上——行高/字体/斑马纹仍由 _populate_result_tree 配置。
    老 Tk 装不上格栅时安静退回无线条，窗口照常起。返回图片元组，调用方必须持有
    （PhotoImage 被 GC 掉元素就成空引用，线会时有时无）。
    """
    images = _install_grid_style(style, master)
    if not images:
        return ()
    try:
        style.layout(_RESULT_STYLE + ".Item", [
            ("Treeitem.padding", {"sticky": "nswe", "children": [
                ("Grid.hline", {"sticky": "sew"}),
                ("Grid.vline", {"sticky": "nse"}),
                ("Treeitem.indicator", {"sticky": "e"}),
                ("Treeitem.image", {"sticky": "nse"}),
                ("Treeitem.text", {"sticky": "nswe"}),
            ]}),
        ])
        style.layout(_RESULT_STYLE, [
            (_RESULT_STYLE + ".heading", {"sticky": "nswe"}),
            (_RESULT_STYLE + ".tree", {"sticky": "nswe"}),
        ])
        style.layout(_RESULT_STYLE + ".heading", [
            ("Treeheading.cell", {"sticky": "nswe"}),
            ("Grid.vline", {"sticky": "nse"}),
            ("Treeheading.border", {"sticky": "nswe", "children": [
                ("Treeheading.padding", {"sticky": "nswe"}),
                ("Treeheading.image", {"sticky": "e"}),
                ("Treeheading.text", {"sticky": "nswe"}),
            ]}),
        ])
    except tk.TclError:
        return ()
    return images


def _result_row_dict(row, columns):
    """结果渲染的行输入统一成 dict：flatten_table_* 给的是按列序的 tuple。"""
    if isinstance(row, dict):
        return row
    return dict(zip(columns, row))


def _populate_result_tree(tree, columns, rows, headings=None,
                          show_row_number=True) -> None:
    """渲染预览/查询/表结构/索引结果：行号、斑马纹、行分隔线、自动列宽、
    数字右对齐、NULL 展示。rows 可为 dict 或按列序的 tuple。
    show_row_number=False 时不加序号列（数据预览用）。"""
    headings = headings or {}
    row_column = "__row__"
    columns = tuple(columns)
    all_columns = (row_column,) + columns if show_row_number else columns
    rows = [_result_row_dict(row, columns) for row in rows]

    for item in tree.get_children():
        tree.delete(item)
    tree["columns"] = all_columns
    style = ttk.Style(tree)
    style.configure(
        _RESULT_STYLE,
        rowheight=RESULT_ROW_HEIGHT,
        font=(FONT_FAMILY, FONT_SIZE),
        background=THEME["surface"],
        fieldbackground=THEME["surface"],
        foreground=THEME["text"],
    )
    tree.configure(style=_RESULT_STYLE)
    tree.tag_configure("odd", background=THEME["surface"], foreground=THEME["text"])
    tree.tag_configure("even", background=THEME["zebra"], foreground=THEME["text"])
    tree.tag_configure("null", foreground=THEME["muted"])

    measure_font = tkfont.Font(font=style.lookup(_RESULT_STYLE, "font"))
    widths = {row_column: 48} if show_row_number else {}
    numeric = {col: False for col in columns}

    for col in columns:
        widths[col] = max(
            80, min(360, measure_font.measure(str(headings.get(col, col))) + 24)
        )

    for row in rows:
        for col in columns:
            value = row.get(col)
            display = "NULL" if value is None else str(value)
            widths[col] = max(
                widths[col], min(360, measure_font.measure(display) + 24)
            )
            if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                numeric[col] = True

    if show_row_number:
        tree.heading(row_column, text="序号")
        tree.column(
            row_column, width=widths[row_column], anchor="center", stretch=False
        )
    for col in columns:
        tree.heading(col, text=headings.get(col, col))
        tree.column(
            col,
            width=widths[col],
            minwidth=widths[col],
            anchor="e" if numeric[col] else "w",
            stretch=True,
        )

    for index, row in enumerate(rows, start=1):
        values = [index] if show_row_number else []
        has_null = False
        for col in columns:
            value = row.get(col)
            if value is None:
                values.append("NULL")
                has_null = True
            else:
                values.append(value)
        tags = ["even" if index % 2 == 0 else "odd"]
        if has_null:
            tags.append("null")
        tree.insert("", "end", values=values, tags=tuple(tags))


def _make_scrollable_tree(parent, columns=()):
    """创建带横纵滚动条的 Treeview，返回 tree 本身。"""
    frame = tk.Frame(parent, bg=THEME["surface"])
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    return tree


class _BrowserRequestGate:
    """按操作 key 维护请求序号，丢弃过期后台结果。"""

    def __init__(self):
        self._sequence = {}

    def next(self, key: str) -> int:
        value = self._sequence.get(key, 0) + 1
        self._sequence[key] = value
        return value

    def is_current(self, key: str, sequence: int) -> bool:
        return self._sequence.get(key) == sequence

# mysql.connector 连接/权限类错误号：判为"连不上"，不再试探建库建表
# （1045 拒绝访问 / 2002 2003 找不到或连不上服务器 / 2013 连接丢失 …）
_CONNECT_ERRNOS = {1045, 1698, 2002, 2003, 2005, 2006, 2013}


# ------------------------------------------------------------------------------
# 多显示器定位：按「目标显示器的工作区」算尺寸与居中坐标（Windows 专用，失败回退）
# ------------------------------------------------------------------------------


def _target_work_area(win=None):
    """定位目标显示器的工作区，返回 (left, top, width, height)；探测不到返回 None。

    win=None：鼠标所在屏（主窗口启动用——双击图标在哪块屏，就在哪块屏打开）；
    win=主窗口：该窗口所在屏（弹窗用——弹窗跟着主窗口，不跑别屏去）。

    为什么不能直接用 tkinter 的 winfo_screenwidth/height：它只反映主屏。
    多显示器下按主屏尺寸算居中坐标，窗口会被甩到主屏上去——主窗口在副屏时，
    弹窗尤其明显（人在大屏上操作，弹窗蹦到小屏去了）。工作区已排除任务栏，
    居中才是视觉正中。非 Windows / 探测失败：返回 None，调用方回退 Tk 度量。
    """
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                        ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        user32 = ctypes.windll.user32
        if win is None:
            p = POINT()
            if not user32.GetCursorPos(ctypes.byref(p)):
                return None
            px, py = p.x, p.y
        else:
            px = win.winfo_rootx() + win.winfo_width() // 2
            py = win.winfo_rooty() + win.winfo_height() // 2
        # MONITOR_DEFAULTTONEAREST：点不在任何显示器上时取最近的一块
        hmon = user32.MonitorFromPoint(POINT(px, py), 2)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return None
        return (mi.rcWork.left, mi.rcWork.top,
                mi.rcWork.right - mi.rcWork.left,
                mi.rcWork.bottom - mi.rcWork.top)
    except Exception:
        return None


def _center_on(win, w, h, area):
    """把 w x h 的窗口放到 area=(left, top, aw, ah) 工作区正中。

    尺寸上限 = 工作区的 90%：留足余量，表单长高点也不会把内容挤出窗外
    （旧代码弹窗高度封顶 70% 屏高，偏紧）。
    """
    left, top, aw, ah = area
    w = min(int(w), int(aw * 0.9))
    h = min(int(h), int(ah * 0.9))
    win.geometry(f"{w}x{h}+{left + max(0, (aw - w) // 2)}"
                 f"+{top + max(0, (ah - h) // 2)}")


# 格栅线（行线 + 列线）：与斑马纹一起提升行边界可读性；项目分组由左侧色条承担。
# ttk 不提供格栅选项，实现见 _install_grid_style。
# 线色 #64748B：对白色和斑马纹底色都保持可见，同时不抢正文。
# test_gui_grid_lines.py 用对比度（不是亮度差）钉住"看得见"这条，换色先跑它
_GRID_COLOR = "#64748B"
_GRID_STYLE = "Grid.Treeview"


def _install_grid_style(style, master):
    """给 Treeview 装格栅线（行线 + 列线），返回要持有防 GC 的图片。

    ttk 没有格栅选项，做法是往 item layout 里加 image 元素：横向 8x1、纵向
    1x64 的纯色图，靠 image 元素的平铺铺满整行整列——列宽行高怎么变线都不断。
    ttk 对每个可见列各画一次 item layout，纵线因此落在每一列右边界；横线每行
    一条，画在文字下层、目录底色上层，选中行的蓝底照样盖住线。

    线放在文字之前：同一层里后画的盖先画的，顺序反了文字会被线压。

    失败（老 Tk 没有 element_create、put 的平铺语义不同）就返回空 tuple：
    格栅是增强项，不该让窗口起不来。图片必须由调用方持有——PhotoImage 被 GC
    掉元素就成了空引用，表现为"线时有时无"。
    """
    hline = tk.PhotoImage(master=master, width=8, height=1)
    hline.put("{" + _GRID_COLOR + "}", to=(0, 0, 8, 1))
    vline = tk.PhotoImage(master=master, width=1, height=64)
    vline.put("{" + _GRID_COLOR + "}", to=(0, 0, 1, 64))
    try:
        # 同一解释器里装第二次会抛 already exists——元素已在，直接复用
        try:
            style.element_create("Grid.hline", "image", hline, sticky="sew")
            style.element_create("Grid.vline", "image", vline, sticky="nse")
        except tk.TclError:
            pass
        style.layout(_GRID_STYLE + ".Item", [
            ("Treeitem.padding", {"sticky": "nswe", "children": [
                ("Grid.hline", {"sticky": "sew"}),
                ("Grid.vline", {"sticky": "nse"}),
                ("Treeitem.indicator", {"sticky": "e"}),
                ("Treeitem.image", {"sticky": "nse"}),
                ("Treeitem.text", {"sticky": "nswe"}),
            ]}),
        ])
        # 派生样式只改 layout，选项（行高/字体/选中色）仍继承 "Treeview"
        style.layout(_GRID_STYLE, [
            (_GRID_STYLE + ".heading", {"sticky": "nswe"}),
            (_GRID_STYLE + ".tree", {"sticky": "nswe"}),
        ])
        # 表头也补纵线，与表格里的列线对齐——否则表头是"敞口"的，格栅只有
        # 下半截。其余元素照抄 clam 默认表头布局，只插入一条线
        style.layout(_GRID_STYLE + ".heading", [
            ("Treeheading.cell", {"sticky": "nswe"}),
            ("Grid.vline", {"sticky": "nse"}),
            ("Treeheading.border", {"sticky": "nswe", "children": [
                ("Treeheading.padding", {"sticky": "nswe"}),
                ("Treeheading.image", {"sticky": "e"}),
                ("Treeheading.text", {"sticky": "nswe"}),
            ]}),
        ])
    except tk.TclError:
        return ()
    return (hline, vline)


# ------------------------------------------------------------------------------
# 连接测试 + 后端选择
# ------------------------------------------------------------------------------


class DriverInstallDialog(tk.Toplevel):
    """缺少驱动时的安装/取消弹窗；安装成功后回调重测连接。"""

    def __init__(self, master, error: MissingDriverError, on_installed):
        super().__init__(master)
        self.error = error
        self.on_installed = on_installed
        self.title("缺少数据库驱动")
        self.resizable(False, False)
        self.transient(master)

        frm = ttk.Frame(self, padding=20)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"数据库类型：{error.db_type}").pack(anchor="w")
        ttk.Label(frm, text=f"缺少驱动：{error.package}").pack(anchor="w")
        ttk.Label(frm, text=f"Python：{_pip_python_executable()}").pack(anchor="w")
        self.status_var = tk.StringVar(
            value="点击“安装驱动”自动安装，成功后重新测试连接。"
        )
        ttk.Label(
            frm,
            textvariable=self.status_var,
            wraplength=520,
            justify="left",
        ).pack(fill="x", pady=(12, 0))

        buttons = ttk.Frame(frm)
        buttons.pack(fill="x", pady=(16, 0))
        self.install_btn = RoundedButton(
            buttons, text="安装驱动", command=self._start_install, variant="primary"
        )
        self.install_btn.pack(side="right")
        self.cancel_btn = RoundedButton(
            buttons, text="取消", command=self.destroy, variant="secondary"
        )
        self.cancel_btn.pack(side="right", padx=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.update_idletasks()
        area = _target_work_area(master) or (
            0,
            0,
            self.winfo_screenwidth(),
            self.winfo_screenheight(),
        )
        _center_on(self, self.winfo_reqwidth(), self.winfo_reqheight(), area)
        self.grab_set()

    def _start_install(self):
        self.install_btn.configure(state="disabled")
        self.cancel_btn.configure(state="disabled")
        self.status_var.set("正在安装驱动，请稍候...")

        def work():
            result = install_driver(self.error.package)
            self.after(0, lambda: self._finish_install(result))

        threading.Thread(target=work, daemon=True).start()

    def _finish_install(self, result: dict):
        if result.get("ok"):
            self.destroy()
            self.on_installed()
            return

        self.install_btn.configure(state="normal")
        self.cancel_btn.configure(state="normal")
        self.status_var.set("安装失败，可重试或取消。")
        messagebox.showerror(
            "驱动安装失败",
            f"{result.get('message', '安装失败')}\n\n{result.get('output', '')}",
            parent=self,
        )


def run_async(win, fn):
    """后台线程跑 fn，完成后回主线程展示结果或驱动安装交互。"""
    win.configure(cursor="watch")

    def work():
        try:
            ok, msg = fn()
        except MissingDriverError as e:
            win.after(
                0,
                lambda: (
                    win.configure(cursor=""),
                    DriverInstallDialog(win, e, lambda: run_async(win, fn)),
                ),
            )
            return
        except Exception as e:
            win.after(
                0,
                lambda: (
                    win.configure(cursor=""),
                    messagebox.showerror(
                        "测试连接",
                        f"❌ {type(e).__name__}: {e}",
                        parent=win,
                    ),
                ),
            )
            return

        win.after(
            0,
            lambda: (
                win.configure(cursor=""),
                messagebox.showinfo(
                    "测试连接",
                    ("✅ " if ok else "❌ ") + msg,
                    parent=win,
                ),
            ),
        )

    threading.Thread(target=work, daemon=True).start()


class DataSourceBrowserWindow(tk.Toplevel):
    """数据源浏览窗口：表列表、表结构、数据预览与只读 SQL 查询。"""

    def __init__(self, master, ds: dict, db_code: str):
        super().__init__(master)
        self.configure(background=THEME["canvas"])
        _configure_theme(ttk.Style(self))
        self.ds = ds
        self.db_code = db_code
        self._closed = False
        self._gate = _BrowserRequestGate()
        self._tables = []
        self._current_table = None
        self._search_after_id = None

        self.withdraw()
        self.title("业务表信息")
        self.transient(master)
        # 行分隔线要在结果表首次渲染前装好；图片由窗口持有防 GC（同主窗口）
        self._grid_images = _install_result_grid_style(ttk.Style(self), self)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _event: self._on_close())

        top_card = _card(self, padding=8)
        top_card.pack(fill="x", padx=12, pady=(12, 8))
        top = tk.Frame(top_card, bg=THEME["surface"])
        top.pack(fill="x")
        info = (
            f"{db_code} · {ds.get('db_type', '')} · {ds.get('conn_url', '')} · "
            f"schema={ds.get('db_schema') or '默认'}"
        )
        tk.Label(
            top,
            text=info,
            font=(FONT_FAMILY, FONT_SIZE),
            fg=THEME["text"],
            bg=THEME["surface"],
            anchor="w",
        ).pack(side="left")
        RoundedButton(top, text="刷新", command=self._on_refresh).pack(side="right")
        RoundedButton(top, text="关闭", command=self._on_close).pack(
            side="right", padx=(0, 8)
        )

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        left_card = _card(body, padding=8)
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(left_card, weight=1)
        body.add(right, weight=4)
        left = tk.Frame(left_card, bg=THEME["surface"])
        left.pack(fill="both", expand=True)

        ttk.Label(left, text="搜索表").pack(anchor="w")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(left, textvariable=self.search_var)
        self.search_entry.pack(fill="x", pady=(4, 8))
        self.search_entry.bind("<KeyRelease>", self._on_search_changed)
        self.table_status = ttk.Label(left, text="加载中...", foreground="#555")
        self.table_status.pack(anchor="w")
        self.table_tree = _make_scrollable_tree(
            left, ("__row__", "table_name", "table_comment")
        )
        self.table_tree.heading("table_name", text="表名")
        self.table_tree.heading("table_comment", text="注释")
        self.table_tree.column("table_name", width=180, anchor="w")
        self.table_tree.column("table_comment", width=220, anchor="w")

        self._query_expanded = False
        self._query_sash = None

        self.query_bar = ttk.Frame(right)
        self.query_bar.pack(side="bottom", fill="x", pady=(8, 0))
        self.query_bar_status = ttk.Label(
            self.query_bar, text="SQL 查询已收起", foreground="#64748B"
        )
        self.query_bar_status.pack(side="left", fill="x", expand=True)
        self.query_toggle_btn = RoundedButton(
            self.query_bar, text="展开查询", command=self._toggle_query_drawer
        )
        self.query_toggle_btn.pack(side="right")

        self.right_body = ttk.Panedwindow(right, orient="vertical")
        self.right_body.pack(fill="both", expand=True)
        self.notebook = ttk.Notebook(self.right_body)
        self.right_body.add(self.notebook, weight=3)
        self.structure_tab = ttk.Frame(self.notebook)
        self.index_tab = ttk.Frame(self.notebook)
        self.preview_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.structure_tab, text="表结构")
        self.notebook.add(self.index_tab, text="索引")
        self.notebook.add(self.preview_tab, text="数据预览")

        self.schema_status = ttk.Label(
            self.structure_tab, text="请选择表", foreground="#555"
        )
        self.schema_status.pack(anchor="w", padx=6, pady=6)
        self.schema_tree = _make_scrollable_tree(
            self.structure_tab, ("field", "comment", "type")
        )
        self.schema_tree.heading("field", text="字段名称")
        self.schema_tree.heading("comment", text="注释")
        self.schema_tree.heading("type", text="字段类型（长度）")
        self.schema_tree.column("field", width=160, anchor="w")
        self.schema_tree.column("comment", width=260, anchor="w")
        self.schema_tree.column("type", width=220, anchor="w")

        self.index_status = ttk.Label(
            self.index_tab, text="请选择表", foreground="#555"
        )
        self.index_status.pack(anchor="w", padx=6, pady=6)
        self.index_tree = _make_scrollable_tree(
            self.index_tab,
            (
                "index_name",
                "column_name",
                "is_unique",
                "is_primary",
                "seq_in_index",
                "index_type",
                "comment",
            ),
        )
        self.index_tree.heading("index_name", text="索引名称")
        self.index_tree.heading("column_name", text="字段名称")
        self.index_tree.heading("is_unique", text="是否唯一")
        self.index_tree.heading("is_primary", text="是否主键")
        self.index_tree.heading("seq_in_index", text="列序号")
        self.index_tree.heading("index_type", text="索引类型")
        self.index_tree.heading("comment", text="备注")
        self.index_tree.column("index_name", width=160, anchor="w")
        self.index_tree.column("column_name", width=140, anchor="w")
        self.index_tree.column("is_unique", width=80, anchor="center")
        self.index_tree.column("is_primary", width=80, anchor="center")
        self.index_tree.column("seq_in_index", width=60, anchor="center")
        self.index_tree.column("index_type", width=100, anchor="w")
        self.index_tree.column("comment", width=220, anchor="w")

        self.preview_status = ttk.Label(
            self.preview_tab, text="请选择表", foreground="#555"
        )
        self.preview_status.pack(anchor="w", padx=6, pady=6)
        self.preview_tree = _make_scrollable_tree(self.preview_tab)
        self.table_tree.bind("<<TreeviewSelect>>", self._on_table_select)

        self.query_box = ttk.LabelFrame(self.right_body, text="SQL 查询（只读）")
        self.sql_text = tk.Text(self.query_box, height=3, wrap="none")
        self.sql_text.pack(fill="x", padx=6, pady=6)

        query_buttons = ttk.Frame(self.query_box)
        query_buttons.pack(fill="x", padx=6)
        self.query_btn = RoundedButton(
            query_buttons, text="执行查询", command=self._on_execute_query,
            variant="primary",
        )
        self.query_btn.pack(side="left")
        RoundedButton(
            query_buttons, text="清空", command=self._on_clear_query
        ).pack(side="left", padx=(8, 0))
        RoundedButton(
            query_buttons, text="收起", command=self._toggle_query_drawer
        ).pack(side="right")
        self.query_status = ttk.Label(
            self.query_box, text="", foreground="#555"
        )
        self.query_status.pack(anchor="w", padx=6, pady=6)
        self.query_tree = _make_scrollable_tree(self.query_box)
        self.query_tree.configure(height=6)
        self.table_tree.bind("<Double-1>", self._on_table_double_click)

        self.update_idletasks()
        area = _target_work_area(master) or (
            0,
            0,
            self.winfo_screenwidth(),
            self.winfo_screenheight(),
        )
        target_width, target_height = browser_window_size(master)
        _center_on(self, target_width, target_height, area)
        self.deiconify()
        self._load_tables("%")

    def _is_alive(self) -> bool:
        if self._closed:
            return False
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _on_close(self):
        self._closed = True
        self.destroy()

    def _run_browser_task(
        self,
        key: str,
        fn,
        on_success,
        on_error,
        on_missing_driver=None,
        on_finish=None,
    ):
        sequence = self._gate.next(key)

        def work():
            try:
                result = fn()
            except ImportError as e:
                package = PIP_PKGS.get(self.ds.get("db_type", ""))
                error = (
                    MissingDriverError(self.ds.get("db_type", ""), package)
                    if package
                    else e
                )
                self.after(
                    0,
                    lambda: self._finish_browser_task(
                        key,
                        sequence,
                        error=error,
                        on_error=on_error,
                        on_missing_driver=on_missing_driver,
                        on_finish=on_finish,
                    ),
                )
            except Exception as e:
                self.after(
                    0,
                    lambda: self._finish_browser_task(
                        key,
                        sequence,
                        error=e,
                        on_error=on_error,
                        on_missing_driver=on_missing_driver,
                        on_finish=on_finish,
                    ),
                )
            else:
                self.after(
                    0,
                    lambda: self._finish_browser_task(
                        key,
                        sequence,
                        result=result,
                        on_success=on_success,
                        on_finish=on_finish,
                    ),
                )

        threading.Thread(target=work, daemon=True).start()

    def _finish_browser_task(
        self,
        key: str,
        sequence: int,
        result=None,
        error=None,
        on_success=None,
        on_error=None,
        on_missing_driver=None,
        on_finish=None,
    ):
        if not self._is_alive() or not self._gate.is_current(key, sequence):
            return
        try:
            if error is not None:
                if isinstance(error, MissingDriverError) and on_missing_driver:
                    DriverInstallDialog(self, error, on_missing_driver)
                else:
                    on_error(error)
            else:
                on_success(result)
        finally:
            if on_finish:
                on_finish()

    def _load_tables(self, keyword: str = "%"):
        self.table_status.configure(text="加载中...")
        from db_auto_router.introspection import search_tables_by_keyword

        self._run_browser_task(
            "tables",
            lambda: search_tables_by_keyword(
                keyword, self.ds, self.db_code, limit=1000
            ),
            self._apply_tables,
            self._show_table_error,
            on_missing_driver=lambda: self._load_tables(keyword),
        )

    def _apply_tables(self, result: dict):
        self._tables = result.get("data", [])
        rows = [
            (item.get("table_name", ""), item.get("table_comment", ""))
            for item in self._tables
        ]
        _populate_result_tree(
            self.table_tree,
            ("table_name", "table_comment"),
            rows,
            headings={"table_name": "表名", "table_comment": "注释"},
        )
        self.table_status.configure(text=f"共 {len(rows)} 张表")
        # 默认选中第一张表：打开窗口/刷新/搜索后结构、索引、预览立即有内容，
        # 不用再点一下。selection_set 会触发 <<TreeviewSelect>> 走同一条加载链路
        children = self.table_tree.get_children()
        if children:
            self.table_tree.selection_set(children[0])
            self.table_tree.focus(children[0])
            self.table_tree.see(children[0])

    def _show_table_error(self, error: BaseException):
        self.table_status.configure(
            text=f"加载失败：{type(error).__name__}: {error}",
            foreground="#C00000",
        )

    def _on_search_changed(self, _event=None):
        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
        keyword = self.search_var.get().strip() or "%"
        self._search_after_id = self.after(
            300, lambda: self._load_tables(keyword)
        )

    def _selected_table_name(self):
        selected = self.table_tree.selection()
        if not selected:
            return None
        return self.table_tree.set(selected[0], "table_name")

    def _on_table_select(self, _event=None):
        table_name = self._selected_table_name()
        if not table_name or table_name == self._current_table:
            return
        self._current_table = table_name
        self._load_table_details(table_name)

    def _load_table_details(self, table_name: str):
        self.schema_status.configure(text="加载中...")
        self.index_status.configure(text="加载中...")
        self.preview_status.configure(text="加载中...")
        from db_auto_router.introspection import get_table_schema

        self._run_browser_task(
            f"schema:{table_name}",
            lambda: get_table_schema(table_name, self.ds, self.db_code),
            self._apply_schema,
            self._show_schema_error,
            on_missing_driver=lambda: self._load_table_details(table_name),
        )
        preview_sql = table_preview_sql(
            table_name, self.ds.get("db_type", "")
        )
        self._run_browser_task(
            f"preview:{table_name}",
            lambda: execute_browser_read_only(
                preview_sql, self.ds, self.db_code,
                max_rows=100, summarize=False,
            ),
            self._apply_preview,
            self._show_preview_error,
            on_missing_driver=lambda: self._load_table_details(table_name),
        )

    def _apply_schema(self, schema: dict):
        columns = schema.get("columns", [])
        indexes = schema.get("indexes", [])
        # 表结构/索引与数据预览同一渲染：行号、斑马纹、行分隔线、内容自适应列宽
        _populate_result_tree(
            self.schema_tree,
            ("field", "comment", "type"),
            flatten_table_columns(schema),
            headings={
                "field": "字段名称",
                "comment": "注释",
                "type": "字段类型（长度）",
            },
        )
        _populate_result_tree(
            self.index_tree,
            (
                "index_name",
                "column_name",
                "is_unique",
                "is_primary",
                "seq_in_index",
                "index_type",
                "comment",
            ),
            flatten_table_indexes(schema),
            headings={
                "index_name": "索引名称",
                "column_name": "字段名称",
                "is_unique": "是否唯一",
                "is_primary": "是否主键",
                "seq_in_index": "列序号",
                "index_type": "索引类型",
                "comment": "备注",
            },
        )
        self.schema_status.configure(text="表结构加载完成")
        self.index_status.configure(
            text=f"共 {len(indexes)} 个索引" if indexes else "无索引"
        )

    def _show_schema_error(self, error: BaseException):
        message = f"加载失败：{type(error).__name__}: {error}"
        self.schema_status.configure(text=message, foreground="#C00000")
        self.index_status.configure(text=message, foreground="#C00000")

    def _apply_preview(self, result: dict):
        rows, columns = browser_result_rows(result)
        _populate_result_tree(
            self.preview_tree, columns, rows, show_row_number=False
        )
        parts = [
            f"{result.get('total_rows', len(rows))} 行",
            f"{result.get('execution_time_ms', 0)} ms",
        ]
        if result.get("warning"):
            parts.append(str(result["warning"]))
        if result.get("note"):
            parts.append(str(result["note"]))
        self.preview_status.configure(text=" | ".join(parts))

    def _show_preview_error(self, error: BaseException):
        self.preview_status.configure(
            text=f"预览失败：{type(error).__name__}: {error}",
            foreground="#C00000",
        )

    def _on_table_double_click(self, _event=None):
        table_name = self._selected_table_name()
        if not table_name:
            return
        sql = table_preview_sql(table_name, self.ds.get("db_type", ""))
        self.sql_text.delete("1.0", "end")
        self.sql_text.insert("1.0", sql)
        if not self._query_expanded:
            self._toggle_query_drawer()
        self._set_query_bar_status(self._sql_summary())
        self.sql_text.focus_set()

    def _on_execute_query(self):
        sql = self.sql_text.get("1.0", "end").strip()
        if not sql:
            self.query_status.configure(text="请输入 SQL")
            self._set_query_bar_status("请输入 SQL")
            return
        self.query_btn.configure(state="disabled")
        self.query_status.configure(text="查询中...")
        self._set_query_bar_status("查询中...")
        self._run_browser_task(
            "query",
            lambda: execute_browser_read_only(sql, self.ds, self.db_code),
            self._apply_query_result,
            self._show_query_error,
            on_missing_driver=lambda: self._on_execute_query(),
            on_finish=lambda: self.query_btn.configure(state="normal"),
        )

    def _apply_query_result(self, result: dict):
        rows, columns = browser_result_rows(result)
        _populate_result_tree(
            self.query_tree, columns, rows, show_row_number=bool(rows)
        )
        parts = [
            f"{result.get('total_rows', len(rows))} 行",
            f"{result.get('execution_time_ms', 0)} ms",
        ]
        if result.get("warning"):
            parts.append(str(result["warning"]))
        if result.get("note"):
            parts.append(str(result["note"]))
        status = " | ".join(parts)
        self.query_status.configure(text=status)
        self._set_query_bar_status(status)

    def _show_query_error(self, error: BaseException):
        _populate_result_tree(self.query_tree, (), [])
        status = f"查询失败：{type(error).__name__}: {error}"
        self.query_status.configure(text=status, foreground="#C00000")
        self._set_query_bar_status(status)

    def _on_clear_query(self):
        self.sql_text.delete("1.0", "end")
        _populate_result_tree(self.query_tree, (), [])
        self.query_status.configure(text="")
        self._set_query_bar_status("SQL 查询已清空")

    def _toggle_query_drawer(self):
        if self._query_expanded:
            try:
                self._query_sash = self.right_body.sashpos(0)
            except tk.TclError:
                self._query_sash = None
            self.right_body.forget(self.query_box)
            self._query_expanded = False
            self.query_toggle_btn.configure(text="展开查询")
            return

        self.right_body.add(self.query_box, weight=2)
        self._query_expanded = True
        self.query_toggle_btn.configure(text="收起查询")
        self.update_idletasks()
        try:
            position = self._query_sash or int(self.right_body.winfo_height() * 0.5)
            self.right_body.sashpos(0, position)
        except tk.TclError:
            pass

    def _sql_summary(self) -> str:
        sql = self.sql_text.get("1.0", "end").strip().replace("\n", " ")
        return sql if len(sql) <= 80 else sql[:77] + "..."

    def _set_query_bar_status(self, text: str):
        self.query_bar_status.configure(text=text)

    def _on_refresh(self):
        self._load_tables("%")


# ------------------------------------------------------------------------------
# 添加/编辑表单（顶部标注当前写入目标）
# ------------------------------------------------------------------------------


class RecordDialog(tk.Toplevel):
    F = (FONT_FAMILY, FONT_SIZE)

    def __init__(self, master, title, backend, v=None):
        super().__init__(master)
        self.configure(background=THEME["canvas"])
        _configure_theme(ttk.Style(self))
        # 构造期间先隐藏：Tk 窗口一旦被映射就按默认尺寸画一帧，之后 geometry()
        # 才拉伸到位——用户会看到"小框闪一下再展开"。撤回到 deiconify 之前都
        # 不可见，首次亮相即最终尺寸/位置（主窗口同理）
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.bind("<Escape>", lambda e: self.destroy())
        self.result = None
        v = v or {}

        # ★ v4.2 写入目标标注：明确告知本次修改落在哪个配置库
        banner = tk.Label(
            self, text=f"当前修改写入：{backend.desc_short}",
            font=(FONT_FAMILY, FONT_SIZE, "bold"),
            fg=THEME["primary"], bg=THEME["heading"],
            anchor="w", padx=16, pady=8)
        banner.pack(fill="x")
        if backend.kind == "mysql":
            tk.Label(self, text="（MCP 正读取此 MySQL 配置库，保存后自动 bump 版本号秒级生效）",
                     font=(FONT_FAMILY, 9), fg=THEME["muted"], bg=THEME["canvas"],
                     anchor="w", padx=16).pack(fill="x")
        else:
            tk.Label(self, text="（MCP 通过文件 mtime 秒级感知变更，保存即生效）",
                     font=(FONT_FAMILY, 9), fg=THEME["muted"], bg=THEME["canvas"],
                     anchor="w", padx=16).pack(fill="x")

        self.var = {k: tk.StringVar(value=str(v.get(k, d)))
                    for k, d in (("dir", "*"), ("name", ""), ("code", ""),
                                 ("type", "mysql"), ("url", ""), ("user", "root"),
                                 ("pwd", ""), ("schema", ""))}
        self.var_def = tk.BooleanVar(value=bool(v.get("default", 0)))
        # v4.6：写操作人工审核开关。默认打勾（安全默认，与老行为一致）；
        # 开发库取消打勾后该数据源的 execute/import_csv/dump_database 全部免确认
        self.var_confirm = tk.BooleanVar(value=bool(v.get("confirm", 1)))
        self.var_show = tk.BooleanVar(value=False)

        form_card = _card(self, padding=12)
        form_card.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        frm = tk.Frame(form_card, bg=THEME["surface"])
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        hints = {
            "dir": "留空或 * = 任意工作空间兜底（单项目推荐）；多项目区分工作空间才填",
            "code": "必填，小写下划线（如 ess_db）；跨库查询用 db_code.table 引用",
            "url": "地址[:端口]，如 127.0.0.1:3306；Oracle 如 10.0.0.1:1521/orcl",
            "schema": ("PG/GaussDB 填 schema（默认 public）、Oracle/达梦 填 owner"
                       "（默认当前登录用户）；MySQL 留空——库名取 db_code"),
        }
        labels = {"dir": "工作空间", "name": "项目名称", "code": "数据库名称",
                  "url": "地址", "user": "用户名", "schema": "Schema/Owner"}
        order = ["dir", "name", "code", "type", "url", "user", "schema", "pwd"]
        widgets = {}

        def add(label, widget, hint=None):
            r = frm.grid_size()[1]
            tk.Label(frm, text=label + "：", font=self.F, fg=THEME["muted"],
                     bg=THEME["surface"])\
                .grid(row=r, column=0, sticky="e", padx=(0, 10), pady=4)
            widget.grid(row=r, column=1, sticky="ew", pady=3)
            if hint:
                tk.Label(frm, text=hint, font=(FONT_FAMILY, 9),
                         fg=THEME["muted"], bg=THEME["surface"])\
                    .grid(row=r + 1, column=1, sticky="w", pady=(0, 2))
            return r + (2 if hint else 1)

        # 输入框宽度按当前取值算：编辑一条 63 字符的路径时，固定 width=30 会把一大半
        # 挡在框外，只能按方向键一点点蹭过去看（列表里早就能完整显示，弹窗反而看不清）。
        # ttk 的 Entry width 以字符 '0' 的宽度为单位，故用像素宽换算。封顶 72 字符，
        # 更长的交给方向键 / Home-End；弹窗整体仍受 _center_on 的 90% 屏高屏宽上限约束
        f_entry = tkfont.Font(font=self.F)
        unit = f_entry.measure("0") or 1

        def entry_w(val):
            return max(30, min(72, int((f_entry.measure(str(val)) + 28) / unit) + 1))

        widgets["type"] = ttk.Combobox(frm, textvariable=self.var["type"],
                                       values=list(VALID_TYPES), state="readonly",
                                       width=15, font=self.F)
        ent_pwd = ttk.Entry(frm, textvariable=self.var["pwd"],
                            width=entry_w(self.var["pwd"].get()),
                            font=self.F, show="*")
        for key in order:
            if key == "type":
                add("数据库类型", widgets["type"])
            elif key == "pwd":
                add("密码", ent_pwd)
                ttk.Checkbutton(frm, text="显示密码", variable=self.var_show,
                                command=lambda: ent_pwd.configure(
                                    show="" if self.var_show.get() else "*"))\
                    .grid(column=1, sticky="w")
            else:
                add(labels[key], ttk.Entry(frm, textvariable=self.var[key],
                                           width=entry_w(self.var[key].get()),
                                           font=self.F), hints.get(key))
        ttk.Checkbutton(frm, text="设为该工作空间默认数据源", variable=self.var_def)\
            .grid(column=1, sticky="w", pady=(5, 0))
        self.chk_confirm = ttk.Checkbutton(frm, text="写操作需人工审核",
                                           variable=self.var_confirm)
        self.chk_confirm.grid(column=1, sticky="w", pady=(5, 0))
        tk.Label(frm, text="取消打勾 = 该数据源的 execute/import_csv/dump_database 免确认"
                            "（开发库随便造数据用）；审计日志照旧记录每一次写操作",
                  font=(FONT_FAMILY, 9), fg=THEME["muted"], bg=THEME["surface"])\
            .grid(column=1, sticky="w")
        if backend.kind == "mysql" and not backend.has_write_confirm():
            # 配置库缺列时勾选了也存不进去——禁用并说明，避免"保存成功但不生效"的静默丢失
            self.chk_confirm.configure(state="disabled")
            tk.Label(frm, text="配置库缺 write_confirm 列，此项暂不生效；补列语句见"
                                " docs/mysql_config.sql v4.6 迁移段",
                     font=(FONT_FAMILY, 9), fg=THEME["danger"], bg=THEME["surface"])\
                .grid(column=1, sticky="w")

        btns = ttk.Frame(self, padding=(20, 2, 20, 10))
        btns.pack(fill="x")
        RoundedButton(btns, text="测试连接", command=self._on_test)\
            .pack(side="left")
        RoundedButton(btns, text="取消", width=9, command=self.destroy)\
            .pack(side="right")
        RoundedButton(btns, text="确定", width=9, command=self._on_ok,
                      variant="primary")\
            .pack(side="right", padx=(0, 10))

        self.update_idletasks()
        # 弹窗在「主窗口所在的那块屏幕」上居中：多显示器下 tkinter 的 screenwidth
        # 只反映主屏，按它算坐标会把弹窗甩到主屏去（主窗口在副屏时最明显）。
        # 尺寸取表单自然尺寸——由 _center_on 封顶在该屏工作区 90% 以内，
        # 小屏也放得下，不会裁掉底部的「确定/取消」按钮
        area = _target_work_area(master) or (
            0, 0, self.winfo_screenwidth(), self.winfo_screenheight())
        _center_on(self, self.winfo_reqwidth(), self.winfo_reqheight(), area)
        # 尺寸/位置都定了才亮相，消除默认尺寸那一帧的闪烁
        self.deiconify()
        self.grab_set()
        self.wait_window()

    def _collect(self):
        return {"dir": self.var["dir"].get().strip() or "*",
                "name": self.var["name"].get().strip(),
                "code": self.var["code"].get().strip(),
                "type": self.var["type"].get(),
                "url": self.var["url"].get().strip(),
                "user": self.var["user"].get().strip(),
                "schema": self.var["schema"].get().strip(),
                "pwd": self.var["pwd"].get(),
                "default": 1 if self.var_def.get() else 0,
                "confirm": 1 if self.var_confirm.get() else 0}

    def _on_ok(self):
        v = self._collect()
        if not v["code"]:
            messagebox.showwarning("提示", "数据库名称必填", parent=self)
            return
        if not v["url"] or not v["user"]:
            messagebox.showwarning("提示", "地址和用户名必填", parent=self)
            return
        self.result = v
        self.destroy()

    def _on_test(self):
        v = self._collect()
        if not v["url"] or not v["user"]:
            messagebox.showwarning("提示", "测试前请先填好「地址」和「用户名」", parent=self)
            return
        run_async(self, lambda: test_conn(v["type"], v["url"], v["user"],
                                          v["pwd"], v["code"]))


# ------------------------------------------------------------------------------
# 主窗口
# ------------------------------------------------------------------------------


class DeleteConfirmDialog(tk.Toplevel):
    """数据源删除确认：只展示名称、编码和工作空间，不暴露连接地址。"""

    def __init__(self, master, row, backend_desc):
        super().__init__(master)
        self.result = False
        self.withdraw()
        self.title("确认删除")
        self.resizable(False, False)
        self.transient(master)
        self.configure(background=THEME["canvas"])
        self.bind("<Escape>", lambda _event: self.destroy())

        d, name, code, _type, _url, _user, _schema, _isdef, _wconf = row
        card = _card(self, padding=16)
        card.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Label(
            card,
            text="确认删除数据源？",
            font=(FONT_FAMILY, 11, "bold"),
        ).pack(anchor="w")
        self.info_label = tk.Label(
            card,
            text=f"数据源：{name or code}\n数据库名称：{code}\n工作空间：{d}",
            font=(FONT_FAMILY, FONT_SIZE),
            fg=THEME["text"],
            bg=THEME["surface"],
            justify="left",
            anchor="w",
        )
        self.info_label.pack(fill="x", pady=(12, 0))
        tk.Label(
            card,
            text=f"写入目标：{backend_desc}",
            font=(FONT_FAMILY, 9),
            fg=THEME["muted"],
            bg=THEME["surface"],
            anchor="w",
            wraplength=520,
        ).pack(fill="x", pady=(8, 0))

        buttons = ttk.Frame(card)
        buttons.pack(fill="x", pady=(16, 0))
        RoundedButton(buttons, text="取消", command=self.destroy).pack(side="right")
        RoundedButton(
            buttons,
            text="确认删除",
            command=self._confirm,
            variant="danger",
        ).pack(side="right", padx=(0, 8))

        self.update_idletasks()
        area = _target_work_area(master) or (
            0, 0, self.winfo_screenwidth(), self.winfo_screenheight()
        )
        _center_on(self, self.winfo_reqwidth(), self.winfo_reqheight(), area)
        self.deiconify()
        self.grab_set()
        self.wait_window()

    def _confirm(self):
        self.result = True
        self.destroy()


def _toolbar_actions(app):
    """按配置后端返回工具栏动作；SQLite 本地文件无需远程刷新。"""
    actions = []
    if (app.backend.kind or "").lower() == "mysql":
        actions.append(("刷新数据源", app.on_refresh))
    actions.extend([
        ("复制", app.on_copy),
        ("添加", app.on_add),
        ("编辑", app.on_edit),
        ("删除", app.on_delete),
        ("测试连接", app.on_test),
        ("重置列宽", app.on_reset_cols),
    ])
    return actions


class App(tk.Tk):
    # 列表列。v4.8 起不再展示 Schema/Owner：它只对 PG/GaussDB/Oracle/达梦有意义，
    # MySQL 数据源这一列恒为空，却常年占着一列宽度。字段本身没动，「编辑」弹窗
    # 里照样能改——只是不再占列表的地方。
    HEADS = ("工作空间", "项目名称", "数据库名称", "类型", "地址", "用户", "默认", "审核")
    # 列宽 = [最小宽度, 伸缩权重]：宽度先按内容实测（见 _natural_width），窗口多余的
    # 空间再按权重分给权重>0 的列；权重 0 的列（类型/默认/审核）恒为内容宽度，不伸缩
    COLS = {"工作空间":   (140, 5),
            "项目名称":   (90,  1),
            "数据库名称": (110, 1),
            "类型":       (70,  0),
            "地址":       (130, 2),
            "用户":       (80,  1),
            "默认":       (50,  0),
            "审核":       (70,  0)}
    # 内容实测宽度的上限。这个帽子只是"别让一列把表格撑爆"的保险丝，不是截断用的——
    # 真实项目路径普遍 50~70 字符（开启 DPI awareness 后约 500~700px），所以目录列
    # 放到 1000px 仍装得下绝大部分真实路径，超出的才是真异常，交给水平滚动条与手工拖宽。
    # 曾经给目录列设 620px，结果两条 63 字符的路径被切——"内容自适应"却自带截断，
    # 等于没做。测试必须走 main() 的真实路径（带 DPI awareness），否则测出来的
    # 文本像素宽比真实渲染窄一大截，会漏掉这类问题
    MAXW = {"工作空间": 1000, "项目名称": 300, "数据库名称": 300, "类型": 100,
            "地址": 400, "用户": 200, "默认": 60, "审核": 90}
    # 项目分组色：一个颜色 = 一个项目，只用于最左侧 8px 色条。
    # 行背景由斑马纹承担，字色统一使用 TEXT_COLOR，三个通道互不兼职。
    # 颜色数量只是"几个项目后开始循环"，相邻两组异色靠 _dir_colors 的顺序分配保证，
    # 与用掉几个颜色无关。项目色不许重复，否则分组失效。
    DIR_COLORS = ("#3B82F6",   # 蓝
                  "#8B5CF6",   # 紫
                  "#10B981",   # 绿
                  "#F59E0B",   # 黄
                  "#EF4444",   # 红
                  "#14B8A6",   # 青
                  "#64748B")   # 灰蓝
    # 正文字色：中性深灰蓝。对白色和斑马纹底色都达 WCAG AA 4.5:1 以上。
    # test_gui_row_styles.py 用相对亮度把"每种底色都达标"钉住，换色先跑它
    TEXT_COLOR = "#1F2937"
    # 内容实测时"文本之外的富余"候选值，从宽到紧。_autofit 取第一个能让总宽塞进可视区的，
    # 所以列宽自适应内容、又不会因为太松而挤出水平滚动条。ttk 单元格内边距实测约 3px，
    # 下限取 6 仍有余量——调小 pad 只会让列紧一点，不会截断文本
    PAD_CHOICES = (24, 18, 14, 10, 8, 6)

    def __init__(self, backend):
        super().__init__()
        self.iconbitmap(default=str(BASE_DIR / "tools" / "mcp-app-icon.ico"))
        # 构造期间先隐藏，理由同 RecordDialog：否则 Tk 先按默认尺寸映射一帧，
        # 再被 geometry() 拉伸，启动时会看到"小框闪一下再展开"
        self.withdraw()
        self.backend = backend
        self.title(f"数据源管理 · db-auto-router 【{backend.desc_short}】")
        self._rows = []
        self._first = not os.path.exists(backend.path) if backend.kind == "sqlite" else False

        # 双击启动即占所在屏幕 90%（宽）× 80%（高，给任务栏留空间），并居中。
        # 多显示器：按鼠标所在屏的工作区算——否则按主屏尺寸/坐标开会把小屏
        # 或副屏上的窗口开错地方（用户双击图标在哪块屏，就该在哪块屏打开）
        self.update_idletasks()
        area = _target_work_area() or (
            0, 0, self.winfo_screenwidth(), self.winfo_screenheight())
        left, top, aw, ah = area
        _center_on(self, int(aw * 0.9), int(ah * 0.8), area)
        self.minsize(int(aw * 0.5), int(ah * 0.45))
        # 尺寸/位置/最小尺寸都定了才亮相：消除启动时默认尺寸小框先闪一帧
        self.deiconify()

        if sys.platform == "win32":
            try:
                for f in ("TkDefaultFont", "TkTextFont", "TkHeadingFont"):
                    tkfont.nametofont(f).configure(family="Microsoft YaHei UI", size=9)
            except Exception:
                pass
        style = ttk.Style(self)
        _configure_theme(style)
        # 格栅线要在建 Treeview 之前装好：style 名是构造参数的一部分。
        # 图片必须持有——被 GC 掉元素就成空引用，线会时有时无。
        self._grid_images = _install_grid_style(style, self)
        self._project_bar_images = _project_bar_images(self, self.DIR_COLORS)
        self.configure(background=THEME["canvas"])

        # 列宽管理状态（v4.8 内容自适应）。三份字典分工：
        #   _natural     —— 本次数据算出来的内容宽度，基准值
        #   _user_widths —— 用户手工拖过的列宽，拖过就不再自动改，直到「重置列宽」
        #   _applied     —— 代码上一次写入的列宽，用于识别"这次变宽是用户拖的"
        self._natural = {}
        self._user_widths = {}
        self._applied = {}
        self._display = []          # 表格里实际显示的值（列宽实测的输入）
        self._laid_out = False      # 是否已完成过一次布局（否则无法区分拖动与初值）
        self._border = 0            # ttk 边框占掉的像素，实测得到，见 _on_xscroll
        self._w_cache = {}          # 文本像素宽记忆，见 _text_width
        self._f_cell = tkfont.Font(font=("Microsoft YaHei UI", 10))
        self._f_head = tkfont.Font(font=("Microsoft YaHei UI", 10, "bold"))

        bar_card = _card(self, padding=8)
        bar_card.pack(fill="x", padx=12, pady=(12, 8))
        for text, cmd in _toolbar_actions(self):
            variant = "primary" if text == "添加" else (
                "danger" if text == "删除" else "secondary"
            )
            RoundedButton(
                bar_card,
                text=text,
                command=cmd,
                width=12,
                variant=variant,
            ).pack(side="left", padx=3)

        table_card = _card(self, padding=8)
        table_card.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        frame = tk.Frame(table_card, bg=THEME["surface"])
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            frame,
            columns=self.HEADS,
            show="tree headings",
            selectmode="browse",
            style=_GRID_STYLE,
        )
        self._configure_project_bar_column(self.tree)
        for col in self.HEADS:
            minw, _weight = self.COLS[col]
            self.tree.heading(col, text=col)
            # stretch=False：列宽完全交给 _layout_columns 管（内容实测 + 权重分配 +
            # 记住手工拖拽）。原来 stretch=True 会让 ttk 自行拉伸，与按权重算出来的
            # 宽度互相打架，也是"拖完又被拽回去"的成因之一
            self.tree.column(col, width=minw, minwidth=minw, anchor="w",
                             stretch=False)
            self._applied[col] = minw
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        # 水平滚动条：列宽按内容算，窗口装不下时就该能横向滚到，而不是把列挤没
        self.hsb = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self._hsb_shown = False
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=self._on_xscroll)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.on_browse())
        self.tree.bind("<Configure>", self._on_tree_resize)
        # 手工拖列：松手时拿当前宽度和"代码上次写入的宽度"对比，变了的就是用户拖的
        self.tree.bind("<ButtonRelease-1>", self._on_click_release)
        self._configure_row_tags(self.tree)

        self.status = ttk.Label(self, text="", style="Status.TLabel")
        self.status.pack(fill="x", side="bottom")
        # 窗口先行：配置库读取放后台线程。
        # 原来 main() 探测一次 + 这里 reload() 一次，两轮 MySQL 往返都发生在
        # mainloop() 之前，窗口要等它们跑完才出现——这是"半天才弹出来"的直接原因。
        self.reload(async_=True)

    @staticmethod
    def _configure_project_bar_column(tree):
        tree.heading("#0", text="")
        tree.column(
            "#0",
            width=PROJECT_BAR_WIDTH,
            minwidth=PROJECT_BAR_WIDTH,
            stretch=False,
            anchor="center",
        )

    # ---- v4.8 列宽：内容自适应 + 手工拖拽不被抹掉 ----

    @staticmethod
    def _dir_key(d):
        """目录分组键：'*' 与空串是同一个意思（任意目录兜底），必须归成同一组。

        否则配置里同时有这两行时，排序后它们挨在一起却是两个颜色，看起来像两个项目。
        """
        return "*" if (d or "").strip() in ("*", "") else d

    def _dir_colors(self, dir_keys):
        """给每个不同目录分配一个色系；相邻目录色系必不相同。

        按出现顺序依次取下一个颜色（循环）。列表按 dir_path 排过序，所以相邻两组
        一定异色——分组边界一眼能看出来。同一个目录永远拿同一个颜色，刷新、滚动、
        增删行之后都不会跳色（这点比"按行号取色"重要：按行号的话删一行后半段的色系
        全变，刚才记住的分组就乱了）。色系内明度档另按组内序号走，见 _row_tags。
        """
        out = {}
        prev = -1
        for k in dict.fromkeys(dir_keys):        # dict.fromkeys 保序去重
            i = (prev + 1) % len(self.DIR_COLORS)
            out[k] = i
            prev = i
        return out

    @staticmethod
    def _shorten_dir(v):
        """目录值的中段省略：段数多时只留首尾各两段，中间换成 …。

        真实配置里 D 盘 16 条路径有 23 字符的共同前缀
        （D:\\workspace\\projects\\）——每行开头一多半都一样，
        差异全挤在末尾，眼睛扫不出区别。留首两段（盘符+工作区根，认得出是哪棵树）
        和末两段（认得出是哪个项目），中间的 projects 之流正是最没信息量的
        那段：D:\\workspace\\…\\platform\\sample_service。

        段数 ≤4 不动：首两段+末两段正好等于全部，插个 … 只会让字符串变更长，
        一段都省不下来。没有分隔符的值（ORACLE工作空间、任意目录兜底）只有一段，
        也不动。只改显示，_rows 里始终是完整路径。

        单值版不知道同列还有哪些值，可能把两条目录省略成同一串——整列调用走
        _shorten_dirs，那里有碰撞保护。
        """
        s = str(v)
        sep = "/" if ("/" in s and "\\" not in s) else "\\"
        segs = s.replace("\\", "/").split("/")
        if len(segs) <= 4:
            return v
        return sep.join(segs[:2]) + sep + "…" + sep + sep.join(segs[-2:])

    def _shorten_dirs(self, dirs):
        """整列做中段省略；省略后两条不同目录若显示相同，冲突项退回完整路径。

        省略靠丢中间段，D:\\ws\\dept\\scm 与 D:\\ws\\projects\\scm 会丢成
        同一串 D:\\ws\\…\\scm——分组和辨识一起出错。所以按显示值归组，一组里
        对应多个真实目录的就整体退回完整路径（同进同退，避免同列两种口径）。
        """
        shown = [self._shorten_dir(d) for d in dirs]
        by_shown = {}
        for d, s in zip(dirs, shown):
            by_shown.setdefault(s, set()).add(d)
        return [s if len(by_shown[s]) == 1 else d for d, s in zip(dirs, shown)]

    def _configure_row_tags(self, tree):
        """注册斑马纹 tag；项目分组由树列中的色条图像承担。"""
        tree.tag_configure("odd", background=THEME["surface"])
        tree.tag_configure("even", background=THEME["zebra"])

    @staticmethod
    def _row_tags(row_index):
        return ["even" if row_index % 2 else "odd"]

    def _text_width(self, text, font=None):
        """文本像素宽（列宽实测用）。测量失败时按字符数粗估，不至于让布局崩掉。

        font 由调用方按「这段文本实际用什么字体渲染」传入（缺省 _f_cell）。
        这条参数是踩过坑留下的：默认数据源曾经整行加粗（_f_bold），而实测对所有
        行都用常规字体量——粗体宽约 5%，63 字符的路径少算近 30px，列宽给到 567px
        而粗体渲染要 573px，最后一个字被切，「重置列宽」每次重算都少算同一笔。
        现在没有加粗行了，但**哪一类行若改用别的字体，这里必须跟着传对应字体**，
        否则列宽会按错字体重算。缓存 key 用字体名而非 Font 对象：tkinter 的
        Font 定义了 __eq__ 却没配 __hash__，直接当 key 会抛 unhashable。

        带记忆：类型/用户/审核这几列的取值高度重复，几百行配置实测时能省掉大量
        重复的 measure() Tcl 往返。路径列取值基本不重复，命中不了缓存，也无妨。
        """
        f = font if font is not None else self._f_cell
        key = (text, str(f))
        hit = self._w_cache.get(key)
        if hit is not None:
            return hit
        try:
            w = f.measure(text)
        except Exception:
            w = len(str(text)) * 8
        self._w_cache[key] = w
        return w

    def _natural_width(self, idx, col, pad):
        """一列的内容宽度 = max(表头宽, 各行取值宽) + pad，夹在 [最小, 上限] 之间。

        pad 是"文本之外的富余"，由 _autofit 按能否塞进可视区挑选（见 PAD_CHOICES）。
        真正决定放不放得下内容的是 ttk 那约 2px 的单元格左内边距，pad 只要 ≥2 就
        不会截断，所以这里怎么调都安全——调小只是列紧一点。

        每一行按**它实际渲染的字体**量（见 _text_width 的踩坑记录）。现在所有行
        统一 _f_cell；表头是粗体，单独用 _f_head 量。
        """
        w = self._text_width(col, self._f_head) + pad + 8   # 表头文字 + 排序箭头
        for row in self._display:
            w = max(w, self._text_width(row[idx]) + pad)
        minw, _weight = self.COLS[col]
        return max(minw, min(w, self.MAXW[col]))

    def _autofit(self):
        """按当前数据重算每一列的内容宽度（用户手工拖过的列除外），再排布一次。

        富余边距 pad 从宽到紧逐个试，取第一个能让总宽塞进可视区的：内容本来就装得下时
        用最松的（列好看），装不下时收紧空白而不是切文本——所以永远不会出现"自适应
        却把内容截断"。收到最紧凑仍塞不下（真·超宽内容），保留最紧凑值，超出的部分
        交给水平滚动条，或用户手工把列拖宽。
        """
        trial = None
        for pad in self.PAD_CHOICES:
            trial = {c: self._natural_width(i, c, pad)
                     for i, c in enumerate(self.HEADS) if c not in self._user_widths}
            total = sum(self._user_widths.get(c, trial.get(c, self.COLS[c][0]))
                        for c in self.HEADS)
            if total <= self.tree.winfo_width() - self._border:
                break
        self._natural = trial or {}
        self._layout_columns()

    def _on_tree_resize(self, event):
        """表格尺寸变化时重算列宽（内容自适应布局）。

        与旧实现的区别：旧代码在每次 <Configure> 里把按权重分配的宽度强写回每一列，
        用户手工拖出来的宽度会被下一次事件直接抹掉——这就是"拖不动列宽"的直接原因。
        现在以 _natural（内容实测）/ _user_widths（用户拖过）为基准，只在有剩余空间时
        把余量按权重分给可伸缩列；空间不足时不动宽度，交给水平滚动条。
        """
        self._layout_columns()

    def _layout_columns(self):
        """内容宽度为基准 + 余量按权重分给可伸缩列，正好填满表格。

        宽度只会"长"不会被压到内容宽度以下：压不下去就横向滚，这是用户能看见长目录的
        前提。整数除法的余数补给最后一个可伸缩列，避免右侧留一条空带。
        """
        # winfo_width() 含 ttk 边框，直接拿它当基准会把列宽填到溢出边框那几个像素，
        # 白闪一条用不上的水平滚动条。减掉实测出来的 _border 才是真正的可视宽度。
        avail = self.tree.winfo_width() - self._border - PROJECT_BAR_WIDTH
        if avail <= 1:                    # 窗口还没映射完，等 <Configure> 再来
            return
        widths = []
        for col in self.HEADS:
            if col in self._user_widths:
                widths.append(self._user_widths[col])
            else:
                widths.append(self._natural.get(col, self.COLS[col][0]))
        extra = avail - sum(widths)
        if extra > 0:
            wsum = sum(self.COLS[c][1] for c in self.HEADS)
            if wsum > 0:
                flex = [i for i, c in enumerate(self.HEADS)
                        if self.COLS[c][1] > 0 and c not in self._user_widths]
                if flex:
                    fsum = sum(self.COLS[self.HEADS[i]][1] for i in flex)
                    given = 0
                    for i in flex[:-1]:
                        add = extra * self.COLS[self.HEADS[i]][1] // fsum
                        widths[i] += add
                        given += add
                    widths[flex[-1]] += extra - given
        # _applied 要先于"相同就跳过"的判断更新：否则一次不写回的布局会让
        # _applied 停留在旧值，用户下次点击就被误判成拖拽
        for col, wd in zip(self.HEADS, widths):
            self._applied[col] = wd
        self._laid_out = True
        if [self.tree.column(c)["width"] for c in self.HEADS] == widths:
            return
        for col, wd in zip(self.HEADS, widths):
            # 双保险取整：widths 全链路是整数运算，但 _user_widths / _natural 是外部
            # 写入的字典，混进浮点会让 Tcl 抛 "expected integer"，整个布局中断在半路
            self.tree.column(col, width=int(round(wd)))

    def _on_click_release(self, event):
        """松手时识别手工拖列：与代码上次写入的宽度不同的列记下来，此后不再自动改。"""
        if not self._laid_out:
            return                     # 还没排布过，当前宽度只是初始最小值，不算用户拖的
        for col in self.HEADS:
            cur = self.tree.column(col)["width"]
            if self._applied.get(col) != cur:
                self._user_widths[col] = cur

    def _on_xscroll(self, first, last):
        """水平滚动条回调：同步滑块，实测边框宽度，并按需显隐滚动条本身。

        显隐只改 frame 内的纵向排布，不影响 tree 的宽度，所以不会触发新的 <Configure>
        回来重算列宽（没有重入循环）。pack 操作用 after_idle 推迟：这个函数是在滚动条
        更新的 C 回调里被叫到的，直接改布局有重入风险。

        为什么要实测 _border：Tk 滚动条协议的 first/last 是文档像素占比，于是内容
        **溢出**时 (last-first) * 总列宽 就是表格真正的可视宽度，与 winfo_width() 的
        差值正是 ttk 边框。winfo_width() 含边框，直接拿它当排布基准会把列宽填到溢出
        边框那几个像素，闪出一条根本用不上的水平滚动条。内容没溢出时 Tk 一律报
        (0, 1)，此时反算出来的是"总列宽"而非可视宽度，不能采信——所以只在 last < 1
        （确实溢出了）时测量。测到新值就重排一次，让列宽按真实可视宽度收敛。
        """
        if self.hsb is not None:
            self.hsb.set(first, last)
        total = sum(self.tree.column(c)["width"] for c in self.HEADS)
        first, last = float(first), float(last)
        if total > 0 and last < 1.0 and last > first:
            border = self.tree.winfo_width() - (last - first) * total
            # 取整：列宽必须是整数，Tcl 不认 "432.0"。这一处若漏了取整，avail 会变成
            # 浮点、算出浮点列宽，tree.column() 当场抛 TclError 把整个布局中断在半路，
            # 留下上一轮的旧宽度——看起来就像"列宽突然全乱了"
            if abs(border - self._border) > 0.5:
                self._border = max(0, int(round(border)))
                self.after_idle(self._layout_columns)      # 按真实可视宽度重排收敛
        # need 放在边框更新之后算：边框一变可视宽度就变，用旧值判断会慢一拍
        need = (
            total + PROJECT_BAR_WIDTH
            > self.tree.winfo_width() - self._border + 1
        )
        if need != self._hsb_shown:
            self.after_idle(self._toggle_hsb, need)

    def _toggle_hsb(self, need):
        if need == self._hsb_shown or self.hsb is None:
            return
        if need:
            self.hsb.pack(side="bottom", fill="x")
        else:
            self.hsb.pack_forget()
        self._hsb_shown = need

    def on_reset_cols(self):
        """重置列宽：忘掉手工拖过的宽度，恢复按当前内容自适应。"""
        self._user_widths.clear()
        self._autofit()

    def reload(self, async_=False):
        """读取配置源并刷新列表。

        async_=True（仅启动路径用）：把 MySQL/SQLite 读取丢到后台线程，窗口先出来，
        数据到了再由 self.after(0, ...) 回到主线程刷 UI。
        async_=False（刷新数据源 / 增删改后）：仍在调用方线程同步执行，
        用户刚做完操作，理所应当立刻看到结果。
        """
        if async_:
            self.status.configure(foreground="#555",
                                  text=f"正在连接 {self.backend.desc_short} …")
            threading.Thread(target=self._reload_worker, daemon=True).start()
        else:
            self._reload_worker()

    def _reload_worker(self):
        """后台线程：只碰后端（连库、读列表、取指纹），不碰任何 tkinter 控件。"""
        try:
            rows = self.backend.fetch_all()
            err = None
        except Exception as e:
            rows, err = [], e
        # v4.7：mysql 失败时归类——是「配置表/库还没建」还是「连不上」，决定弹什么框
        problem = None
        if err is not None and self.backend.kind == "mysql":
            try:
                problem = self.backend.classify_problem(err)
            except Exception:
                problem = None
        try:
            fp_text = self.backend.fingerprint_text()
        except Exception:
            fp_text = ""
        if threading.current_thread() is threading.main_thread():
            self._apply_rows(rows, err, fp_text, problem)
        else:
            # tkinter 非线程安全：UI 更新必须回主线程
            self.after(0, lambda: self._apply_rows(rows, err, fp_text, problem))

    def _apply_rows(self, rows, err, fp_text, problem=None):
        """主线程：把读到的数据渲染进表格。problem 见 _reload_worker（mysql 错误归类）。"""
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self._display = []
        if err is not None:
            self._rows = []
            # v4.7：区分「配置表/库还没建」与「连不上」——前者一键初始化，
            # 后者才提示检查连接。小白第一次用多半是前者。
            if problem == "no_table":
                self._prompt_init("配置库里还没有数据源配置表 mcp_datasource_config")
                return
            if problem == "no_database":
                self._prompt_init(f"配置库 {self.backend.db} 还不存在")
                return
            self.status.configure(
                text=f"❌ 读取 {self.backend.desc} 失败: {type(err).__name__}: {err}\n"
                     f"（可用 --backend sqlite|mysql 切换后端）", foreground="#C00000")
            if self.backend.kind == "mysql":
                # 连不上时给可行动的选项，而不是只留一行红字——窗口已经在，不会一片空白
                messagebox.showerror(
                    "无法连接 MySQL 配置库",
                    f"{self.backend.desc}\n\n{type(err).__name__}: {err}\n\n"
                    "可选操作：\n"
                    "  · 确认 MySQL 服务已启动\n"
                    "  · 检查 .env 的 MCP_CONFIG_* 连接信息（账号/密码/库名）\n"
                    "  · 用 --backend sqlite 编辑本地文件模式")
            return
        self._rows = rows
        display = []
        # 项目分组由最左侧色条承担，行背景只负责斑马纹。
        color_of = self._dir_colors([self._dir_key(r[0]) for r in rows])
        # 目录列先按当前数据做中段省略，再进 values——省略的是显示文本，
        # self._rows 里始终是完整路径，编辑/复制/删除/测试都读它（见 _sel）
        shown_dirs = self._shorten_dirs(
            [d if d not in ("*", "") else "*（任意工作空间兜底）" for d in (r[0] for r in rows)])
        for i, (d, name, code, t, url, user, schema, isdef, wconf) in enumerate(self._rows):
            color_idx = color_of[self._dir_key(d)]
            # v4.8：db_schema 不再进 values——列表不展示 Schema/Owner 列。
            # self._rows 里仍保留该字段，编辑/测试/删除都按 9 元组解包，不受影响
            vals = (shown_dirs[i],
                    name, code, t, url, user,
                    "✓" if isdef == 1 else "",
                    "✓" if wconf == 1 else "✗ 免")
            display.append(vals)
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                tags=tuple(self._row_tags(i)),
                values=vals,
                image=self._project_bar_images[color_idx],
            )
        self._display = display
        # 数据变了内容宽度就可能变（新增一行更长的路径），重算后再排布
        self._autofit()
        self.status.configure(
            foreground="#555",
            text=f"共 {len(self._rows)} 条 ｜ {fp_text} ｜ 双击行查看/查询 ｜ 同色系=同一工作空间（项目）｜ "
                 f"保存后 MCP 下一次查询自动生效（秒级），无需调 refresh_datasources ｜ "
                 f"MCP 版本 v{cfg.MCP_SERVER_INFO['version']}")
        if self._first:
            self._first = False
            messagebox.showinfo("提示", f"已创建配置库：\n{self.backend.path}\n\n"
                                       "当前为空，点击「添加」注册第一个数据源。", parent=self)

    def _prompt_init(self, reason):
        """mysql 模式：配置表/库缺失，弹框问是否一键初始化（小白向）。"""
        self.status.configure(text=f"⚠ {reason}，等待是否初始化…", foreground="#B35400")
        go = messagebox.askyesno(
            "初始化配置表",
            f"{self.backend.desc}\n\n{reason}。\n\n"
            "是否现在一键初始化？将自动：\n"
            "  · 创建配置库（若不存在）\n"
            "  · 创建 mcp_datasource_config（数据源配置表）\n"
            "  · 创建 mcp_config_meta（版本号表）\n"
            "  · 已存在的内容不会被改动或删除\n\n"
            "选「是」立即初始化；选「否」可稍后手动执行 docs/mysql_config.sql。",
            icon="question", parent=self)
        if not go:
            self.status.configure(
                text="已跳过初始化 ｜ 稍后可重新打开本工具，或手动执行 docs/mysql_config.sql",
                foreground="#555")
            return
        self._do_init()

    def _do_init(self):
        """后台线程执行初始化，完成后回主线程提示并重载列表。"""
        self.status.configure(text="正在初始化配置表，请稍候…", foreground="#B35400")
        self.configure(cursor="watch")

        def work():
            ok, msg = self.backend.init_schema()

            def done():
                self.configure(cursor="")
                if ok:
                    messagebox.showinfo(
                        "初始化完成",
                        f"{msg}\n\n配置表已就绪，点击「添加」注册第一个数据源。",
                        parent=self)
                    self.reload(async_=True)
                else:
                    self.status.configure(text=f"❌ 初始化失败：{msg}", foreground="#C00000")
                    messagebox.showerror("初始化失败", msg, parent=self)

            self.after(0, done)

        threading.Thread(target=work, daemon=True).start()

    def on_refresh(self):
        """刷新数据源：重读配置源全量列表 + 显示变更指纹（mtime/版本号）。
        MCP 侧靠指纹自动感知变更，此操作用于人工核对当前状态。"""
        prev_fp = self.backend.fingerprint()
        self.reload()
        new_fp = self.backend.fingerprint()
        changed = (prev_fp is not None and new_fp is not None and prev_fp != new_fp)
        fp_text = self.backend.fingerprint_text()
        self.status.configure(
            text=f"数据源列表已刷新，共 {len(self._rows)} 条")
        messagebox.showinfo(
            "刷新数据源完成",
            f"已重新读取：{self.backend.desc}\n\n"
            f"数据源数量：{len(self._rows)} 条\n"
            f"变更指纹：{fp_text}\n\n"
            + ("⚠ 刚检测到外部修改，MCP 下一次查询即为新配置。\n\n"
               if changed else
               "MCP 侧自动感知变更（SQLite 文件 mtime / MySQL 配置版本号），\n"
               "改完配置后的下一次查询即为新配置，无需调 refresh_datasources。\n\n"))

    def _sel(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("提示", "请先选中一条数据源", parent=self)
            return None
        return self._rows[int(sel[0])]

    def on_copy(self):
        """复制选中数据源：除「工作空间」外全部沿用，工作空间名后加 _copy。

        v4.8：主键是 (dir_path, db_code)，两边都照抄必然撞唯一约束，所以副本必须换个
        身份。按既定做法 _copy 加在工作空间上（C:\\proj → C:\\proj_copy），数据库名称
        不动——副本的用途是"给另一个工作空间用的同一套连接参数"，改完地址就能指向另一个库。

        例外：源行的工作空间是兜底值 '*' 或空串时，'*_copy' 是一个永远匹配不到任何工作区的
        死路径（dir_path 是精确匹配当前工作空间的，见 datasources._load_datasources_*）。
        此时退回给数据库名称加 _copy、工作空间保持兜底值，并强制取消默认标记——同一工作空间下
        两个 is_default=1 会让"哪个是默认"变没准。弹框说明原因，不做静默降级。
        """
        row = self._sel()
        if not row:
            return
        d, name, code, t, url, user, schema, isdef, wconf = row
        fallback = (d or "").strip() in ("*", "")
        base = {"dir": d if fallback else d + "_copy",
                "name": name,
                "code": code + "_copy" if fallback else code,
                "type": t, "url": url, "user": user, "schema": schema or "",
                "pwd": self.backend.fetch_pwd(d, code),
                "default": 0 if fallback else isdef,
                "confirm": wconf}
        if fallback:
            messagebox.showinfo(
                "复制说明",
                f"源数据源「{code}」的工作目录是兜底值 {d!r}（任意目录生效）。\n\n"
                f"若给它加 _copy 会得到 {d + '_copy'!r}——一个匹配不到任何工作区的死路径，\n"
                f"所以本次改为复制出「{code}_copy」，工作目录仍为 {d!r}，并取消默认标记。\n\n"
                f"保存后可在「编辑」弹窗里把工作目录改成目标项目路径。", parent=self)
        vals = base
        while True:
            dlg = RecordDialog(self, f"复制数据源：{code}", self.backend, vals)
            if not dlg.result:
                return
            ok, msg = self.backend.save_row(None, dlg.result)
            if ok:
                warning = self.backend.bump_version()
                if warning:
                    messagebox.showwarning("版本号更新失败", warning, parent=self)
                return self.reload()
            messagebox.showerror("复制失败", msg, parent=self)
            vals = dlg.result

    def on_add(self):
        vals = None
        while True:
            dlg = RecordDialog(self, "添加数据源", self.backend, vals)
            if not dlg.result:
                return
            ok, msg = self.backend.save_row(None, dlg.result)
            if ok:
                warning = self.backend.bump_version()
                if warning:
                    messagebox.showwarning("版本号更新失败", warning, parent=self)
                self.reload()
                messagebox.showinfo(
                    "添加成功",
                    "数据源已添加，MCP 下一次查询自动生效。",
                    parent=self,
                )
                return
            messagebox.showerror("添加失败", msg, parent=self)
            vals = dlg.result

    def on_browse(self):
        row = self._sel()
        if not row:
            return
        d, _name, code, _type, _url, _user, _schema, _isdef, _wconf = row
        ds = row_to_datasource(row, self.backend.fetch_pwd(d, code))
        DataSourceBrowserWindow(self, ds, code)

    def on_edit(self):
        row = self._sel()
        if not row:
            return
        d, name, code, t, url, user, schema, isdef, wconf = row
        base = {"dir": d, "name": name, "code": code, "type": t, "url": url,
                "user": user, "schema": schema or "",
                "pwd": self.backend.fetch_pwd(d, code), "default": isdef,
                "confirm": wconf}
        while True:
            dlg = RecordDialog(self, f"编辑数据源：{code}", self.backend, base)
            if not dlg.result:
                return
            ok, msg = self.backend.save_row((d, code), dlg.result)
            if ok:
                warning = self.backend.bump_version()
                if warning:
                    messagebox.showwarning("版本号更新失败", warning, parent=self)
                self.reload()
                messagebox.showinfo(
                    "修改成功",
                    "数据源修改已保存，MCP 下一次查询自动生效。",
                    parent=self,
                )
                return
            messagebox.showerror("保存失败", msg, parent=self)
            base = dlg.result

    def on_delete(self):
        row = self._sel()
        if not row:
            return
        d, name, code, t, url, user, schema, isdef, wconf = row
        dlg = DeleteConfirmDialog(self, row, self.backend.desc_short)
        if dlg.result:
            self.backend.delete_row(d, code)
            warning = self.backend.bump_version()
            if warning:
                messagebox.showwarning("版本号更新失败", warning, parent=self)
            self.reload()

    def on_test(self):
        row = self._sel()
        if not row:
            return
        d, name, code, t, url, user, schema, isdef, wconf = row
        run_async(self, lambda: test_conn(t, url, user,
                                          self.backend.fetch_pwd(d, code), code))


def _prewarm_imports(backend):
    """后台预热重导入，与随后的窗口构造重叠，避免串行叠加到启动时间上。

    datasources → workspace → asyncio（连带 ssl / pywin32）实测约 190ms，
    mysql.connector 约 600ms。这两笔原来都要等 reload 后台线程跑到才第一次导入，
    那时窗口已经建好——用户看到的就是"窗口出来了，数据空转好几秒"。
    这里提前在子线程里导一遍，靠导入锁与后续真实导入安全共存（同一模块只初始化一次，
    后到者直接拿缓存）。失败无所谓：真正的用点会自己再报一次错，这里只求预热。
    """
    def _work():
        try:
            import db_auto_router.datasources  # noqa: F401  列探测用（两种后端都要）
        except Exception:
            pass
        if backend.kind == "mysql":
            try:
                import mysql.connector  # noqa: F401  仅 mysql 后端需要驱动
            except Exception:
                pass

    threading.Thread(target=_work, daemon=True).start()


def main():
    if sys.platform == "win32":
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    if not claim_or_restore():
        return
    ap = argparse.ArgumentParser(description="数据源管理 GUI（v5.0 双后端）")
    ap.add_argument("--backend", choices=("sqlite", "mysql"), default=None,
                    help="强制指定编辑的后端（默认跟随 .env 的 MCP_CONFIG_MODE）")
    args = ap.parse_args()

    backend, mismatch = get_backend(args.backend)
    # v4.7：删掉这里的 mysql 连通性预探测。
    # 它和 App.__init__ 里的 reload() 会连查两次配置库，且都堵在 mainloop() 之前，
    # 窗口要等两轮 MySQL 往返才出现。现在连接与读取全部走 App 的后台线程，
    # 连不上时由 App._apply_rows() 弹同样的提示（窗口已在，不再一片空白后直接退出）。

    # 重导入预热：放在窗口构造之前，让 asyncio/mysql.connector 的导入与
    # App.__init__ 的控件构建、以及下面可能出现的模式提醒对话框重叠进行
    _prewarm_imports(backend)

    if mismatch:
        # --backend 强制值与 .env 模式不一致：MCP 读的不是这个库，改动不生效
        root = tk.Tk(); root.withdraw()
        go_on = messagebox.askyesno(
            "模式提醒",
            f"当前 .env 为 MCP_CONFIG_MODE={cfg.CFG_MODE}，MCP 读的是 {cfg.CFG_MODE} 配置库；\n"
            f"本次通过 --backend 强制编辑 {backend.kind}，改动不会生效。\n\n仍要继续吗？",
            icon="warning")
        root.destroy()
        if not go_on:
            sys.exit(0)

    app = App(backend)
    app.mainloop()


if __name__ == "__main__":
    main()
