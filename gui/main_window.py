# -*- coding: utf-8 -*-
"""主窗口：时间范围查询 + 分Bin信息查询。"""
from __future__ import annotations

import datetime as _dt
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QDateTime, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QCompleter, QDateTimeEdit,
    QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
    QWidget,
)

from core import exporter
from core.import_sn import extract_sns
from core.multi_code import CATEGORY_LABELS, detect_code_type_by_header
from core.custom_query import find_column_by_header
from core.registry import Registry
from .settings_dialog import SettingsDialog
from .workers import (
    ExportSheets, Worker, make_bin_task, make_custom_query_task, make_export_task, make_import_task,
    make_multi_code_task, make_multi_table_task, make_time_task,
)

PREVIEW_ROW_CAP = 1000


def _ts() -> str:
    return _dt.datetime.now().strftime("%Y%m%d_%H%M%S")


class MainWindow(QMainWindow):
    def __init__(self, config: dict, config_path: Path, output_dir: Path,
                 registry: Registry):
        super().__init__()
        self.config = config
        self.config_path = config_path
        self.output_dir = output_dir
        self.registry = registry

        self._workers: set[Worker] = set()
        self._export_context: dict[Worker, tuple[QPushButton, QPushButton, QPlainTextEdit, Path]] = {}
        self._bin_result: dict | None = None
        self._time_result: dict | None = None
        self._multi_result: dict | None = None
        self._multi_forced_type: str | None = None
        self._custom_result: dict | None = None
        self._custom_file: tuple[list[str], list[list]] | None = None
        self._custom_loaded_table: str | None = None
        self._custom_cancel_event: threading.Event | None = None
        self._mt_result: dict | None = None
        self._time_save_dir_current: Path | None = None

        self.setWindowTitle("数据直连查询程序")
        self.resize(1200, 800)
        self._build_ui()
        self._center_on_screen()

    # ---------------- UI 结构 ----------------
    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())

        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(18, 14, 18, 14)
        body_lay.setSpacing(10)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_time_tab(), "时间范围查询")
        self.tabs.addTab(self._build_multi_table_tab(), "多表查找")
        self.tabs.addTab(self._build_bin_tab(), "分Bin信息查询")
        self.tabs.addTab(self._build_multi_tab(), "多码转换")
        self.tabs.addTab(self._build_custom_tab(), "自定义查询")
        body_lay.addWidget(self.tabs)
        root.addWidget(body, 1)

        self.setCentralWidget(central)

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        hlay = QHBoxLayout(header)
        hlay.setContentsMargins(24, 13, 24, 13)
        hlay.setSpacing(14)

        logo = QLabel("DB")
        logo.setObjectName("appLogo")
        logo.setFixedSize(44, 44)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hlay.addWidget(logo)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("数据直连查询程序")
        title.setObjectName("appTitle")
        subtitle = QLabel("SQL Server 生产数据查询 · 时间范围 / 多表 / 分Bin / 多码 / 自定义")
        subtitle.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        hlay.addLayout(title_box)
        hlay.addStretch(1)

        self.settings_btn = QPushButton("⚙  设置")
        self.settings_btn.setObjectName("ghost")
        self.settings_btn.clicked.connect(self._open_settings)
        hlay.addWidget(self.settings_btn)
        return header

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    # ---------------- 通用小组件 ----------------
    def _banner(self, text: str, accent: str) -> QLabel:
        b = QLabel(text)
        b.setWordWrap(True)
        b.setProperty("banner", accent)
        return b

    def _card(self, title: str, accent: str,
              header_widgets: list[QWidget] | None = None,
              lead_widgets: list[QWidget] | None = None, *,
              header_only: bool = False) -> tuple[QFrame, QVBoxLayout]:
        """卡片：彩色标题栏 + 白色内容区，模块边界清晰。

        lead_widgets : 紧跟标题右侧的控件（与标题保持一定间距，靠左）；
        header_widgets: 最右侧的控件（靠右）；
        header_only: 使用留白较多的单行选项栏，隐藏空白内容区。
        """
        card = QFrame()
        card.setObjectName("card")
        card.setProperty("accent", accent)
        outer = QVBoxLayout(card)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        if title or header_widgets or lead_widgets:
            head = QFrame()
            head.setObjectName("cardHead")
            head.setProperty("accent", accent)
            head.setProperty("fullCard", header_only)
            header = QHBoxLayout(head)
            header_padding = 10 if header_only else 4
            header.setContentsMargins(16, header_padding, 16, header_padding)
            header.setSpacing(16 if header_only else 9)
            if title:
                t = QLabel(title)
                t.setProperty("cardTitle", True)
                t.setProperty("accent", accent)
                header.addWidget(t)
            if lead_widgets:
                header.addSpacing(20)
                for w in lead_widgets:
                    header.addWidget(w)
            header.addStretch(1)
            if header_widgets:
                for w in header_widgets:
                    header.addWidget(w)
            outer.addWidget(head)

        body = QWidget()
        body.setObjectName("cardBody")
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(16, 7, 16, 7)
        body_lay.setSpacing(7)
        outer.addWidget(body, 1)
        if header_only:
            body.hide()
        return card, body_lay

    @staticmethod
    def _hint(text: str) -> QLabel:
        h = QLabel(text)
        h.setProperty("hint", True)
        h.setWordWrap(True)
        return h

    def _make_log_progress(self) -> tuple[QPlainTextEdit, QProgressBar]:
        log = QPlainTextEdit()
        log.setObjectName("logView")
        log.setReadOnly(True)
        log.setFixedHeight(82)
        log.setPlaceholderText("日志输出…")
        progress = QProgressBar()
        progress.setVisible(False)
        progress.setTextVisible(True)
        return log, progress

    # ---------------- 时间范围页 ----------------
    def _build_time_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        lay.setSpacing(8)

        save_dir_name = self._time_save_dir().name
        lay.addWidget(self._banner(
            f"时间范围查询：逐张表查询，每查完一张立即保存到「{save_dir_name}_日期时间」文件夹（中断不丢数据）；"
            "默认只导出有用字段，可切换为全部字段（不含 TestData / JsonData）。", "green"))

        # ① 选择数据表（筛选/全选/清空 与标题同一行）
        self.table_filter = QLineEdit()
        self.table_filter.setPlaceholderText("筛选表名…")
        self.table_filter.setFixedWidth(160)
        self.table_filter.textChanged.connect(self._filter_tables)
        all_btn = QPushButton("全选")
        all_btn.setObjectName("secondary")
        all_btn.clicked.connect(lambda: self._set_all_tables(True))
        none_btn = QPushButton("清空")
        none_btn.setObjectName("secondary")
        none_btn.clicked.connect(lambda: self._set_all_tables(False))

        card1, c1 = self._card("① 选择数据表", "green",
                               header_widgets=[self.table_filter, all_btn, none_btn])
        self.table_list = QListWidget()
        for name in self.registry.table_names():
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.table_list.addItem(item)
        # 固定只显示 3 行，为下方“查询结果 / 输出信息”留出更多空间
        self.table_list.setUniformItemSizes(True)
        row_h = self.table_list.sizeHintForRow(0)
        if row_h <= 0:
            row_h = 24
        self.table_list.setFixedHeight(3 * row_h + 2 * self.table_list.frameWidth())
        c1.addWidget(self.table_list)
        lay.addWidget(card1)

        # ② 查询条件（开始/结束/SN过滤 与标题同一行；按钮在第二行右下）
        self.time_start = QDateTimeEdit(QDateTime.currentDateTime().addDays(-1))
        self.time_end = QDateTimeEdit(QDateTime.currentDateTime())
        for ed in (self.time_start, self.time_end):
            ed.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
            ed.setCalendarPopup(True)
        self.sn_filter = QLineEdit()
        self.sn_filter.setPlaceholderText("SN 过滤（可选，% 通配符）")
        self.sn_filter.setFixedWidth(210)

        card2, c2 = self._card(
            "② 查询条件", "orange",
            header_widgets=[QLabel("开始:"), self.time_start,
                            QLabel("结束:"), self.time_end, self.sn_filter])

        self.time_include_all = QCheckBox("导出全部字段")
        self.time_include_all.setChecked(self.config["app"].get("time_query_include_all", False))
        self.time_format = QComboBox()
        self.time_format.addItems(["xlsx", "csv"])
        self.time_query_btn = QPushButton("开始查询")
        self.time_query_btn.setObjectName("primary")
        self.time_query_btn.clicked.connect(self._on_time_query)
        self.time_export_btn = QPushButton("导出结果")
        self.time_export_btn.setObjectName("secondary")
        self.time_export_btn.setEnabled(False)
        self.time_export_btn.clicked.connect(self._on_time_export)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(self.time_include_all)
        row2.addWidget(QLabel("格式:"))
        row2.addWidget(self.time_format)
        row2.addStretch(1)
        row2.addWidget(self.time_query_btn)
        row2.addWidget(self.time_export_btn)
        c2.addLayout(row2)
        lay.addWidget(card2)

        # ③ 查询结果（预览表 与标题同一行、位于右侧）
        self.preview_combo = QComboBox()
        self.preview_combo.setMinimumWidth(300)
        self.preview_combo.currentIndexChanged.connect(self._on_preview_changed)
        card3, c3 = self._card("③ 查询结果", "teal",
                               header_widgets=[QLabel("预览表:"), self.preview_combo])
        self.time_table = QTableWidget()
        self.time_table.setAlternatingRowColors(True)
        self.time_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        c3.addWidget(self.time_table)
        lay.addWidget(card3, 1)

        self.time_log, self.time_progress = self._make_log_progress()
        lay.addWidget(self.time_progress)
        lay.addWidget(self.time_log)
        return w

    # ---------------- 多表查找页 ----------------
    def _build_multi_table_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        lay.setSpacing(8)

        lay.addWidget(self._banner(
            "多表查找：将输入码与勾选表的 SN 字段直接匹配，"
            "每张表结果可分开或合并导出。支持批量粘贴或导入文件（有/无标题行均可）。", "purple"))

        # ① 选择数据表
        self.mt_filter = QLineEdit()
        self.mt_filter.setPlaceholderText("筛选表名…")
        self.mt_filter.setFixedWidth(160)
        self.mt_filter.textChanged.connect(self._filter_mt_tables)
        mt_all_btn = QPushButton("全选")
        mt_all_btn.setObjectName("secondary")
        mt_all_btn.clicked.connect(lambda: self._set_mt_tables(True))
        mt_none_btn = QPushButton("清空")
        mt_none_btn.setObjectName("secondary")
        mt_none_btn.clicked.connect(lambda: self._set_mt_tables(False))
        card1, c1 = self._card("① 选择数据表", "green",
                               header_widgets=[self.mt_filter, mt_all_btn, mt_none_btn])
        self.mt_table_list = QListWidget()
        for name in self.registry.table_names():
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.mt_table_list.addItem(item)
        self.mt_table_list.setUniformItemSizes(True)
        row_h = self.mt_table_list.sizeHintForRow(0)
        if row_h <= 0:
            row_h = 24
        self.mt_table_list.setFixedHeight(3 * row_h + 2 * self.mt_table_list.frameWidth())
        c1.addWidget(self.mt_table_list)
        lay.addWidget(card1)

        # ② 输入码
        card2, c2 = self._card("② 输入码", "blue")
        self.mt_codes = QPlainTextEdit()
        self.mt_codes.setPlaceholderText("每行输入一个数据表 SN 字段中的值")
        self.mt_codes.setFixedHeight(88)
        c2.addWidget(self.mt_codes)
        c2.addWidget(self._hint("48位SN与部件码之间的转换请使用「多码转换」。"))
        lay.addWidget(card2)

        # ③ 查询选项
        self.mt_format = QComboBox()
        self.mt_format.addItems(["xlsx", "csv"])
        self.mt_format.currentTextChanged.connect(self._on_mt_format_changed)
        self.mt_include_all = QCheckBox("导出全部字段")
        self.mt_same_file = QCheckBox("将查询的多表数据保存在同一个文件中")
        self.mt_keep_latest = QCheckBox("有重复数据时，查找结果只保留最新一条")
        self.mt_import_btn = QPushButton("导入查找")
        self.mt_import_btn.setObjectName("secondary")
        self.mt_import_btn.clicked.connect(self._on_mt_import)
        self.mt_query_btn = QPushButton("开始查询")
        self.mt_query_btn.setObjectName("primary")
        self.mt_query_btn.clicked.connect(self._on_mt_query)
        self.mt_export_btn = QPushButton("导出结果")
        self.mt_export_btn.setObjectName("secondary")
        self.mt_export_btn.setEnabled(False)
        self.mt_export_btn.clicked.connect(self._on_mt_export)

        card3, c3 = self._card("③ 查询选项", "orange")
        row3a = QHBoxLayout()
        row3a.setSpacing(10)
        row3a.addWidget(QLabel("导出格式:"))
        row3a.addWidget(self.mt_format)
        row3a.addWidget(self.mt_include_all)
        row3a.addWidget(self.mt_same_file)
        row3a.addStretch(1)
        c3.addLayout(row3a)
        row3b = QHBoxLayout()
        row3b.setSpacing(10)
        row3b.addWidget(self.mt_keep_latest)
        row3b.addStretch(1)
        row3b.addWidget(self.mt_import_btn)
        row3b.addWidget(self.mt_query_btn)
        row3b.addWidget(self.mt_export_btn)
        c3.addLayout(row3b)
        lay.addWidget(card3)

        # ④ 查询结果
        self.mt_preview_combo = QComboBox()
        self.mt_preview_combo.setMinimumWidth(300)
        self.mt_preview_combo.currentIndexChanged.connect(self._on_mt_preview_changed)
        card4, c4 = self._card("④ 查询结果", "teal",
                               header_widgets=[QLabel("预览表:"), self.mt_preview_combo])
        self.mt_table = QTableWidget()
        self.mt_table.setAlternatingRowColors(True)
        self.mt_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        c4.addWidget(self.mt_table)
        lay.addWidget(card4, 1)

        self.mt_log, self.mt_progress = self._make_log_progress()
        lay.addWidget(self.mt_progress)
        lay.addWidget(self.mt_log)
        return w

    # ---------------- 分Bin 页 ----------------
    def _build_bin_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        lay.setSpacing(8)

        lay.addWidget(self._banner(
            "分Bin信息查询：输入一个 D结尾9位码 或 7结尾9位码，自动识别码类型并级联查询 "
            "8 张关联数据表，一键生成汇总文件。支持批量粘贴（每行一个码）。", "blue"))

        card1, c1 = self._card("① 输入 SN 码", "blue")
        self.bin_codes = QPlainTextEdit()
        self.bin_codes.setPlaceholderText("每行一个码，例如：\nXXXX1234D\nXXXX12347")
        self.bin_codes.setFixedHeight(88)
        c1.addWidget(self.bin_codes)
        c1.addWidget(self._hint("D结尾9位码 = Bracket_SN　·　7结尾9位码 = CS_SN　（程序自动识别）"))
        lay.addWidget(card1)

        card2, c2 = self._card("② 查询选项", "purple")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.bin_format = QComboBox()
        self.bin_format.addItems(["xlsx", "csv"])
        self.bin_include_code = QCheckBox("首列加“查询码”")
        self.bin_include_code.setChecked(bool(self.config["app"].get("include_query_code", True)))
        self.bin_import_btn = QPushButton("导入查找")
        self.bin_import_btn.setObjectName("secondary")
        self.bin_import_btn.clicked.connect(self._on_bin_import)
        self.bin_query_btn = QPushButton("开始查询")
        self.bin_query_btn.setObjectName("primary")
        self.bin_query_btn.clicked.connect(self._on_bin_query)
        self.bin_export_btn = QPushButton("导出汇总文件")
        self.bin_export_btn.setObjectName("secondary")
        self.bin_export_btn.setEnabled(False)
        self.bin_export_btn.clicked.connect(self._on_bin_export)
        row.addWidget(QLabel("导出格式:"))
        row.addWidget(self.bin_format)
        row.addWidget(self.bin_include_code)
        row.addStretch(1)
        row.addWidget(self.bin_import_btn)
        row.addWidget(self.bin_query_btn)
        row.addWidget(self.bin_export_btn)
        c2.addLayout(row)
        lay.addWidget(card2)

        card3, c3 = self._card("③ 查询结果", "green")
        self.bin_table = QTableWidget()
        self.bin_table.setAlternatingRowColors(True)
        self.bin_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        c3.addWidget(self.bin_table)
        lay.addWidget(card3, 1)

        self.bin_log, self.bin_progress = self._make_log_progress()
        lay.addWidget(self.bin_progress)
        lay.addWidget(self.bin_log)
        return w

    # ---------------- 多码转换页 ----------------
    def _build_multi_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        lay.setSpacing(8)

        lay.addWidget(self._banner(
            "多码转换：输入任意一类码，自动查出其他类别的码。支持勾选要查询/输出的码类别，"
            "支持批量粘贴或导入文件（自动识别列）。", "purple"))

        card1, c1 = self._card("① 输入码", "blue")
        self.multi_codes = QPlainTextEdit()
        self.multi_codes.setPlaceholderText(
            "每行一个码，支持批量粘贴\n例如 XXXX1234D、XXXX12347 或 48 位 SN")
        self.multi_codes.textChanged.connect(self._on_multi_codes_edited)
        c1.addWidget(self.multi_codes)
        self.multi_codes.ensurePolished()
        self.multi_codes.setFixedHeight(88 - self.multi_codes.fontMetrics().lineSpacing())
        c1.addWidget(self._hint("按长度/结尾字符自动识别码类别（D/7/M/E/C/B/H/9/I 结尾 或 18位 A/B 或 48位）"))
        lay.addWidget(card1)

        # ② 选择码类别
        cat_all_btn = QPushButton("全选")
        cat_all_btn.setObjectName("secondary")
        cat_all_btn.clicked.connect(lambda: self._set_multi_categories(True))
        cat_none_btn = QPushButton("清空")
        cat_none_btn.setObjectName("secondary")
        cat_none_btn.clicked.connect(lambda: self._set_multi_categories(False))
        card2, c2 = self._card("② 选择码类别", "green",
                               header_widgets=[cat_all_btn, cat_none_btn])
        self.multi_category_list = QListWidget()
        _default_on = {"Bracket_SN", "CS_SN", "SN48"}
        for key, label in CATEGORY_LABELS:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if key in _default_on else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.multi_category_list.addItem(item)
        self.multi_category_list.setUniformItemSizes(True)
        row_h = self.multi_category_list.sizeHintForRow(0)
        if row_h <= 0:
            row_h = 24
        self.multi_category_list.setFixedHeight(4 * row_h + 2 * self.multi_category_list.frameWidth())
        c2.addWidget(self.multi_category_list)
        lay.addWidget(card2)

        self.multi_format = QComboBox()
        self.multi_format.addItems(["xlsx", "csv"])
        self.multi_include_input = QCheckBox("首列加输入码")
        self.multi_include_input.setChecked(True)
        self.multi_import_btn = QPushButton("导入查找")
        self.multi_import_btn.setObjectName("secondary")
        self.multi_import_btn.clicked.connect(self._on_multi_import)
        self.multi_query_btn = QPushButton("开始转换")
        self.multi_query_btn.setObjectName("primary")
        self.multi_query_btn.clicked.connect(self._on_multi_query)
        self.multi_export_btn = QPushButton("导出结果")
        self.multi_export_btn.setObjectName("secondary")
        self.multi_export_btn.setEnabled(False)
        self.multi_export_btn.clicked.connect(self._on_multi_export)
        card3, _ = self._card(
            "③ 转换选项", "orange",
            lead_widgets=[QLabel("导出格式:"), self.multi_format, self.multi_include_input],
            header_widgets=[self.multi_import_btn, self.multi_query_btn, self.multi_export_btn],
            header_only=True,
        )
        lay.addWidget(card3)

        card4, c4 = self._card("④ 转换结果", "teal")
        self.multi_table = QTableWidget()
        self.multi_table.setAlternatingRowColors(True)
        self.multi_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        c4.addWidget(self.multi_table)
        lay.addWidget(card4, 1)

        self.multi_log, self.multi_progress = self._make_log_progress()
        lay.addWidget(self.multi_progress)
        lay.addWidget(self.multi_log)
        return w

    # ---------------- 自定义查询页 ----------------
    def _build_custom_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 10, 4, 4)
        lay.setSpacing(8)

        lay.addWidget(self._banner(
            "自定义查询：选择数据表，用表里的某个字段作为查找键，查询该表其他一个或多个字段。"
            "支持手动输入或导入带标题行的文件。", "teal"))

        # ① 选择数据表 & 输入码（数据表选择框与标题同一行）
        self.custom_table_combo = QComboBox()
        self.custom_table_combo.addItems(self.registry.table_names())
        self.custom_table_combo.setMinimumWidth(220)
        card1, c1 = self._card("① 选择数据表 & 输入码", "blue",
                               header_widgets=[QLabel("数据表:"), self.custom_table_combo])

        self.custom_codes = QPlainTextEdit()
        self.custom_codes.setPlaceholderText("每行一个查找码，或点击「导入查找」导入文件")
        self.custom_codes.setFixedHeight(64)
        c1.addWidget(self.custom_codes)
        c1.addWidget(self._hint("导入的文件第一行为标题行，从第二行开始为查找数据"))
        lay.addWidget(card1)

        # ② 列配置（导入/加载按钮与标题同一行）
        self.custom_import_btn = QPushButton("导入查找")
        self.custom_import_btn.setObjectName("secondary")
        self.custom_import_btn.clicked.connect(self._on_custom_import)
        self.custom_load_btn = QPushButton("加载列配置")
        self.custom_load_btn.setObjectName("secondary")
        self.custom_load_btn.clicked.connect(self._on_custom_load)
        card2, c2 = self._card("② 列配置", "purple",
                               header_widgets=[self.custom_import_btn, self.custom_load_btn])

        map_row = QHBoxLayout()
        map_row.setSpacing(10)
        map_row.addWidget(QLabel("查找字段:"))
        self.custom_lookup_combo = QComboBox()
        map_row.addWidget(self.custom_lookup_combo, 1)
        map_row.addWidget(QLabel("映射字段:"))
        self.custom_map_combo = QComboBox()
        map_row.addWidget(self.custom_map_combo, 1)
        c2.addLayout(map_row)

        qf_row = QHBoxLayout()
        qf_row.setSpacing(10)
        qf_row.addWidget(QLabel("查询字段（勾选一个或多个）:"))
        self.custom_output_filter = QLineEdit()
        self.custom_output_filter.setPlaceholderText("搜索字段…")
        self.custom_output_filter.textChanged.connect(self._filter_custom_output)
        qf_row.addWidget(self.custom_output_filter, 1)
        c2.addLayout(qf_row)

        self.custom_output_list = QListWidget()
        self.custom_output_list.setMaximumHeight(130)
        c2.addWidget(self.custom_output_list)
        lay.addWidget(card2)

        # ③ 查询选项（复选项与按钮与小标题同一行）
        self.custom_keep_latest = QCheckBox("有重复数据时，查找结果只保留最新一条")
        self.custom_keep_latest.setChecked(True)
        self.custom_query_btn = QPushButton("开始查询")
        self.custom_query_btn.setObjectName("primary")
        self.custom_query_btn.clicked.connect(self._on_custom_query)
        self.custom_cancel_btn = QPushButton("取消")
        self.custom_cancel_btn.setObjectName("secondary")
        self.custom_cancel_btn.setVisible(False)
        self.custom_cancel_btn.clicked.connect(self._on_custom_cancel)
        self.custom_export_btn = QPushButton("导出结果")
        self.custom_export_btn.setObjectName("secondary")
        self.custom_export_btn.setEnabled(False)
        self.custom_export_btn.clicked.connect(self._on_custom_export)
        card3, _ = self._card("③ 查询选项", "orange",
                              lead_widgets=[self.custom_keep_latest],
                              header_widgets=[self.custom_query_btn,
                                              self.custom_cancel_btn,
                                              self.custom_export_btn],
                              header_only=True)
        lay.addWidget(card3)

        # ④ 查询结果
        card4, c4 = self._card("④ 查询结果", "green")
        self.custom_table = QTableWidget()
        self.custom_table.setAlternatingRowColors(True)
        self.custom_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        c4.addWidget(self.custom_table)
        lay.addWidget(card4, 1)

        self.custom_log, self.custom_progress = self._make_log_progress()
        lay.addWidget(self.custom_progress)
        lay.addWidget(self.custom_log)
        return w

    # ---------------- 工具 ----------------
    @staticmethod
    def _log(log: QPlainTextEdit, msg: str) -> None:
        log.appendPlainText(msg)

    @staticmethod
    def _log_query_speed(log: QPlainTextEdit, count: int, elapsed: float, count_basis: str) -> None:
        rate = f"{count / elapsed:,.1f} 条/秒" if elapsed > 0 else "—"
        log.appendPlainText(
            f"总查询量 {count:,} 条（{count_basis}），查询耗时 {elapsed:,.3f} 秒，"
            f"平均查询速度 {rate}。"
        )

    @staticmethod
    def _ensure_suffix(path: str, suffix: str) -> str:
        if not path.lower().endswith(suffix):
            return path + suffix
        return path

    def _start_worker(self, worker: Worker) -> None:
        self._workers.add(worker)
        worker.finished.connect(self._release_worker)
        worker.start()

    @Slot()
    def _release_worker(self) -> None:
        worker = self.sender()
        self._workers.discard(worker)
        worker.deleteLater()

    def _start_export(self, jobs: list[tuple[Path, ExportSheets]], fmt: str, target: Path,
                      export_button: QPushButton, query_button: QPushButton,
                      log: QPlainTextEdit) -> None:
        export_button.setEnabled(False)
        query_button.setEnabled(False)
        self._log(log, f"正在导出到：{target}")
        worker = Worker(make_export_task(jobs, fmt))
        self._export_context[worker] = (export_button, query_button, log, target)
        worker.finished_ok.connect(self._on_export_done)
        worker.failed.connect(self._on_export_failed)
        self._start_worker(worker)

    @Slot(object)
    def _on_export_done(self, _result) -> None:
        export_button, query_button, log, target = self._export_context.pop(self.sender())
        export_button.setEnabled(True)
        query_button.setEnabled(True)
        self._log(log, f"已导出：{target}")
        QMessageBox.information(self, "导出完成", f"已导出到：\n{target}")

    @Slot(str)
    def _on_export_failed(self, msg: str) -> None:
        export_button, query_button, log, _ = self._export_context.pop(self.sender())
        export_button.setEnabled(True)
        query_button.setEnabled(True)
        self._log(log, f"导出失败：{msg}")
        QMessageBox.critical(self, "导出失败", msg)

    def _fill_table(self, table: QTableWidget, headers: list[str],
                    rows: list[list], cap: int = PREVIEW_ROW_CAP,
                    log: QPlainTextEdit | None = None) -> None:
        table.clear()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels([str(h) for h in headers])
        shown = rows[:cap]
        table.setRowCount(len(shown))
        for r, row in enumerate(shown):
            for c, v in enumerate(row):
                text = "" if v is None else str(v)
                table.setItem(r, c, QTableWidgetItem(text))
        if len(rows) > cap and log is not None:
            self._log(log, f"（预览仅显示前 {cap} 行，导出时包含全部 {len(rows)} 行）")

    def _set_all_tables(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.table_list.count()):
            self.table_list.item(i).setCheckState(state)

    def _filter_tables(self, text: str) -> None:
        for i in range(self.table_list.count()):
            item = self.table_list.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    def _date_epoch(self) -> str:
        return str(self.config["app"].get("date_epoch", "1900-01-01") or "1900-01-01")

    def _time_save_dir(self) -> Path:
        """时间范围查询“查完一张立即存一张”的保存目录（不含运行时间戳）。

        优先取 config.json 的 app.time_save_dir；为空则默认“程序目录/多表时间范围查询”。
        """
        cfg = str(self.config["app"].get("time_save_dir") or "").strip()
        if cfg:
            return Path(cfg)
        return self.config_path.parent / "多表时间范围查询"

    def _time_save_dir_for_run(self) -> Path:
        """一次查询运行的保存目录：默认目录名追加时间戳，避免多次运行覆盖同一文件夹。

        若用户在 config.json 里显式配置了 app.time_save_dir，则原样使用（不加时间戳）。
        """
        cfg = str(self.config["app"].get("time_save_dir") or "").strip()
        if cfg:
            return Path(cfg)
        ts = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return self.config_path.parent / f"多表时间范围查询_{ts}"

    # ---------------- 多表查找 ----------------
    def _filter_mt_tables(self, text: str) -> None:
        for i in range(self.mt_table_list.count()):
            item = self.mt_table_list.item(i)
            item.setHidden(text.lower() not in item.text().lower())

    def _set_mt_tables(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.mt_table_list.count()):
            self.mt_table_list.item(i).setCheckState(state)

    def _mt_selected_tables(self) -> list[str]:
        names = []
        for i in range(self.mt_table_list.count()):
            item = self.mt_table_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                names.append(item.text())
        return names

    def _on_mt_format_changed(self, fmt: str) -> None:
        if fmt == "csv":
            self.mt_same_file.setChecked(False)
            self.mt_same_file.setEnabled(False)
        else:
            self.mt_same_file.setEnabled(True)

    def _on_mt_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入查找文件", str(self.output_dir), "表格文件 (*.xlsx *.csv)")
        if not path:
            return
        self.mt_import_btn.setEnabled(False)
        worker = Worker(make_import_task(
            path, self.config["app"].get("sn_aliases", {})))
        worker.finished_ok.connect(self._on_mt_import_done)
        worker.failed.connect(self._on_mt_import_failed)
        self._start_worker(worker)

    def _on_mt_import_done(self, result) -> None:
        self.mt_import_btn.setEnabled(True)
        headers, rows = result
        sn_aliases = self.config["app"].get("sn_aliases", {})
        detected = detect_code_type_by_header(headers, sn_aliases)
        if detected is None:
            col_idx, col_name = 0, None
        else:
            col_idx, _, col_name = detected

        codes: list[str] = []
        seen: set[str] = set()
        for r in rows:
            if col_idx >= len(r):
                continue
            v = r[col_idx]
            if v is None or str(v).strip() == "":
                continue
            s = str(v).strip()
            if s not in seen:
                seen.add(s)
                codes.append(s)
        if not codes:
            QMessageBox.warning(self, "导入结果", "文件中没有找到可用的码数据。")
            return
        self.mt_codes.blockSignals(True)
        self.mt_codes.setPlainText("\n".join(codes))
        self.mt_codes.blockSignals(False)
        msg = f"已导入 {len(codes)} 个码" + (f"，识别到列：{col_name}" if col_name else "")
        self._log(self.mt_log, msg)
        QMessageBox.information(self, "导入完成", msg)

    def _on_mt_import_failed(self, msg: str) -> None:
        self.mt_import_btn.setEnabled(True)
        QMessageBox.warning(self, "导入失败", msg)

    def _on_mt_query(self) -> None:
        table_names = self._mt_selected_tables()
        if not table_names:
            QMessageBox.warning(self, "提示", "请至少勾选一张要查询的数据表。")
            return
        codes = [ln.strip() for ln in self.mt_codes.toPlainText().splitlines() if ln.strip()]
        if not codes:
            QMessageBox.warning(self, "提示", "请先输入或导入查找码。")
            return
        include_all = self.mt_include_all.isChecked()
        keep_latest = self.mt_keep_latest.isChecked()
        conn = self.config["connection"]
        timeout = int(self.config["app"].get("query_timeout", 600))

        self.mt_query_btn.setEnabled(False)
        self.mt_export_btn.setEnabled(False)
        self.mt_progress.setRange(0, len(codes))
        self.mt_progress.setValue(0)
        self.mt_progress.setFormat("正在连接数据库…")
        self.mt_progress.setVisible(True)
        self._log(self.mt_log, f"开始多表查找：{len(table_names)} 张表，{len(codes)} 个码……")

        worker = Worker(make_multi_table_task(
            conn, timeout, self.registry, table_names, codes, include_all, keep_latest,
            date_epoch=self._date_epoch()))
        worker.progress.connect(self._on_mt_progress)
        worker.finished_ok.connect(self._on_mt_done)
        worker.failed.connect(self._on_mt_failed)
        self._start_worker(worker)

    def _on_mt_progress(self, cur: int, total: int, msg: str) -> None:
        if total <= 0:
            self.mt_progress.setRange(0, 0)
            self.mt_progress.setFormat(msg)
        else:
            self.mt_progress.setRange(0, total)
            self.mt_progress.setValue(cur)
            self.mt_progress.setFormat(f"{msg}（{cur:,}/{total:,}）")

    def _on_mt_done(self, result: dict) -> None:
        self.mt_query_btn.setEnabled(True)
        self.mt_progress.setVisible(False)
        self._mt_result = result
        tables = result["tables"]

        self.mt_preview_combo.blockSignals(True)
        self.mt_preview_combo.clear()
        for t in tables:
            self.mt_preview_combo.addItem(t["name"], t)
        self.mt_preview_combo.blockSignals(False)

        self._log(self.mt_log,
                  f"查询完成：共 {len(result['codes'])} 个码，{len(tables)} 张表。")
        for t in tables:
            self._log(self.mt_log, f"  {t['name']}：{len(t['rows'])} 行")
        for detail in result.get("diagnostics", []):
            self._log(self.mt_log, detail)
        self._log_query_speed(self.mt_log, result["queried_count"], result["elapsed_seconds"],
                              "各表已查不同 SN 合计")

        self.mt_export_btn.setEnabled(bool(tables))
        if tables:
            self.mt_preview_combo.setCurrentIndex(0)
            self._on_mt_preview_changed(0)

    def _on_mt_failed(self, msg: str) -> None:
        self.mt_query_btn.setEnabled(True)
        self.mt_progress.setVisible(False)
        self._log(self.mt_log, f"查询出错：{msg}")
        QMessageBox.critical(self, "查询失败", msg)

    def _on_mt_preview_changed(self, _index: int) -> None:
        t = self.mt_preview_combo.currentData()
        if not t:
            return
        self._fill_table(self.mt_table, t["headers"], t["rows"], log=self.mt_log)

    def _on_mt_export(self) -> None:
        if not self._mt_result:
            return
        tables = self._mt_result["tables"]
        if not tables:
            QMessageBox.warning(self, "提示", "没有可导出的数据。")
            return
        fmt = self.mt_format.currentText()
        ts = _ts()
        same_file = (fmt == "xlsx") and self.mt_same_file.isChecked()

        if same_file:
            default = str(self.output_dir / f"多表查找_{ts}.xlsx")
            path, _ = QFileDialog.getSaveFileName(
                self, "导出结果", default, "Excel 文件 (*.xlsx)")
            if not path:
                return
            target = Path(self._ensure_suffix(path, ".xlsx"))
            jobs = [(target, [(t["name"], t["headers"], t["rows"]) for t in tables])]
        else:
            folder = QFileDialog.getExistingDirectory(self, "选择保存文件夹", str(self.output_dir))
            if not folder:
                return
            target = Path(folder)
            jobs = [(target / f"{exporter.safe_filename(t['name'])}_{ts}.{fmt}",
                     [(t["name"], t["headers"], t["rows"])]) for t in tables]

        self._start_export(jobs, fmt, target, self.mt_export_btn, self.mt_query_btn, self.mt_log)

    # ---------------- 设置 ----------------
    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec():
            self.config = dlg.result_config()
            from config.schema import save_config
            save_config(self.config, self.config_path)
            self.bin_include_code.setChecked(bool(self.config["app"].get("include_query_code", True)))
            QMessageBox.information(self, "设置", "配置已保存到 config.json。")

    # ---------------- 分Bin查询 ----------------
    def _on_bin_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入查找文件", str(self.output_dir), "表格文件 (*.xlsx *.csv)")
        if not path:
            return
        self.bin_import_btn.setEnabled(False)
        worker = Worker(make_import_task(
            path, self.config["app"].get("sn_aliases", {})))
        worker.finished_ok.connect(self._on_bin_import_done)
        worker.failed.connect(self._on_bin_import_failed)
        self._start_worker(worker)

    def _on_bin_import_done(self, result) -> None:
        self.bin_import_btn.setEnabled(True)
        headers, rows = result
        sn_aliases = self.config["app"].get("sn_aliases", {})
        sns, col_name, fallback = extract_sns(headers, rows, sn_aliases)
        if not sns:
            QMessageBox.warning(self, "导入结果", "文件中没有找到可用的 SN 数据。")
            return
        self.bin_codes.setPlainText("\n".join(sns))
        if fallback:
            msg = f"已导入 {len(sns)} 个 SN。未识别到 Bracket_SN/CS_SN 列，已使用第一列。"
        else:
            msg = f"已导入 {len(sns)} 个 SN。识别到列：{col_name}"
        self._log(self.bin_log, msg)
        QMessageBox.information(self, "导入完成", msg)

    def _on_bin_import_failed(self, msg: str) -> None:
        self.bin_import_btn.setEnabled(True)
        QMessageBox.warning(self, "导入失败", msg)

    def _on_bin_query(self) -> None:
        codes = [ln.strip() for ln in self.bin_codes.toPlainText().splitlines() if ln.strip()]
        if not codes:
            QMessageBox.warning(self, "提示", "请先输入至少一个 SN 码。")
            return
        self._start_bin_worker(codes)

    def _start_bin_worker(self, codes: list[str]) -> None:
        include_code = self.bin_include_code.isChecked()
        conn = self.config["connection"]
        timeout = int(self.config["app"].get("query_timeout", 600))
        self.bin_query_btn.setEnabled(False)
        self.bin_export_btn.setEnabled(False)
        self.bin_progress.setVisible(True)
        self.bin_progress.setRange(0, len(codes))
        self._log(self.bin_log, f"开始分Bin查询，共 {len(codes)} 个码……")

        worker = Worker(make_bin_task(
            conn, timeout, self.registry, codes, include_code, self._date_epoch()))
        worker.progress.connect(self._on_bin_progress)
        worker.finished_ok.connect(self._on_bin_done)
        worker.failed.connect(self._on_bin_failed)
        self._start_worker(worker)

    def _on_bin_progress(self, cur: int, total: int, msg: str) -> None:
        self.bin_progress.setRange(0, max(1, total))
        self.bin_progress.setValue(cur)
        self.bin_progress.setFormat(f"{msg}（{cur}/{total}）")

    def _on_bin_done(self, result: dict) -> None:
        self.bin_query_btn.setEnabled(True)
        self.bin_progress.setVisible(False)
        self._bin_result = result
        self._fill_table(self.bin_table, result["headers"], result["rows"], log=self.bin_log)
        self._log(self.bin_log, f"查询完成：成功 {len(result['rows']) - len(result['errors'])} 行，"
                                f"失败 {len(result['errors'])} 行。")
        errors = result["errors"]
        if errors:
            details = "\n".join(f"  ✗ {e['code']}: {e['error']}" for e in errors[:100])
            self._log(self.bin_log, details)
            if len(errors) > 100:
                self._log(self.bin_log, f"日志显示前 100 条失败明细，共 {len(errors):,} 条。")
        for detail in result.get("diagnostics", []):
            self._log(self.bin_log, detail)
        self._log_query_speed(self.bin_log, len(result["rows"]), result["elapsed_seconds"],
                              "输入码")
        self.bin_export_btn.setEnabled(True)

    def _on_bin_failed(self, msg: str) -> None:
        self.bin_query_btn.setEnabled(True)
        self.bin_progress.setVisible(False)
        self._log(self.bin_log, f"查询出错：{msg}")
        QMessageBox.critical(self, "查询失败", msg)

    def _on_bin_export(self) -> None:
        if not self._bin_result:
            return
        fmt = self.bin_format.currentText()
        headers = self._bin_result["headers"]
        rows = self._bin_result["rows"]
        default = str(self.output_dir / f"分Bin信息_{_ts()}.{fmt}")
        file_filter = "Excel 文件 (*.xlsx)" if fmt == "xlsx" else "CSV 文件 (*.csv)"
        path, _ = QFileDialog.getSaveFileName(self, "导出汇总文件", default, file_filter)
        if not path:
            return
        target = Path(self._ensure_suffix(path, f".{fmt}"))
        self._start_export([(target, [("分Bin信息", headers, rows)])], fmt, target,
                           self.bin_export_btn, self.bin_query_btn, self.bin_log)

    # ---------------- 多码转换 ----------------
    def _set_multi_categories(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.multi_category_list.count()):
            self.multi_category_list.item(i).setCheckState(state)

    def _selected_multi_categories(self) -> list[str]:
        keys = []
        for i in range(self.multi_category_list.count()):
            item = self.multi_category_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                keys.append(item.data(Qt.ItemDataRole.UserRole))
        return keys

    def _on_multi_codes_edited(self) -> None:
        self._multi_forced_type = None

    def _on_multi_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入查找文件", str(self.output_dir), "表格文件 (*.xlsx *.csv)")
        if not path:
            return
        self.multi_import_btn.setEnabled(False)
        worker = Worker(make_import_task(
            path, self.config["app"].get("sn_aliases", {})))
        worker.finished_ok.connect(self._on_multi_import_done)
        worker.failed.connect(self._on_multi_import_failed)
        self._start_worker(worker)

    def _on_multi_import_done(self, result) -> None:
        self.multi_import_btn.setEnabled(True)
        headers, rows = result
        sn_aliases = self.config["app"].get("sn_aliases", {})
        detected = detect_code_type_by_header(headers, sn_aliases)
        if detected is None:
            col_idx, forced_type, col_name, fallback = 0, None, None, True
        else:
            col_idx, forced_type, col_name = detected
            fallback = False

        sns: list[str] = []
        seen: set[str] = set()
        for r in rows:
            if col_idx >= len(r):
                continue
            v = r[col_idx]
            if v is None or str(v).strip() == "":
                continue
            s = str(v).strip()
            if s not in seen:
                seen.add(s)
                sns.append(s)
        if not sns:
            QMessageBox.warning(self, "导入结果", "文件中没有找到可用的码数据。")
            return
        self.multi_codes.blockSignals(True)
        self.multi_codes.setPlainText("\n".join(sns))
        self.multi_codes.blockSignals(False)
        self._multi_forced_type = forced_type
        if fallback:
            msg = f"已导入 {len(sns)} 个码。未识别到列类型，将按码特征自动识别。"
        else:
            msg = f"已导入 {len(sns)} 个码。识别到列：{col_name}（类型 {forced_type}）。"
        self._log(self.multi_log, msg)
        QMessageBox.information(self, "导入完成", msg)

    def _on_multi_import_failed(self, msg: str) -> None:
        self.multi_import_btn.setEnabled(True)
        QMessageBox.warning(self, "导入失败", msg)

    def _on_multi_query(self) -> None:
        codes = [ln.strip() for ln in self.multi_codes.toPlainText().splitlines() if ln.strip()]
        if not codes:
            QMessageBox.warning(self, "提示", "请先输入或导入至少一个码。")
            return
        selected_categories = self._selected_multi_categories()
        if not selected_categories:
            QMessageBox.warning(self, "提示", "请至少勾选一类要查询的码。")
            return
        conn = self.config["connection"]
        timeout = int(self.config["app"].get("query_timeout", 600))
        forced_type = self._multi_forced_type
        include_input = self.multi_include_input.isChecked()
        self.multi_query_btn.setEnabled(False)
        self.multi_export_btn.setEnabled(False)
        self.multi_progress.setVisible(True)
        self.multi_progress.setRange(0, len(codes))
        self._log(self.multi_log, f"开始多码转换，共 {len(codes)} 个码……")

        worker = Worker(make_multi_code_task(
            conn, timeout, codes, selected_categories, forced_type, include_input))
        worker.progress.connect(self._on_multi_progress)
        worker.finished_ok.connect(self._on_multi_done)
        worker.failed.connect(self._on_multi_failed)
        self._start_worker(worker)

    def _on_multi_progress(self, cur: int, total: int, msg: str) -> None:
        self.multi_progress.setRange(0, max(1, total))
        self.multi_progress.setValue(cur)
        self.multi_progress.setFormat(f"{msg}（{cur}/{total}）")

    def _on_multi_done(self, result: dict) -> None:
        self.multi_query_btn.setEnabled(True)
        self.multi_progress.setVisible(False)
        self._multi_result = result
        self._fill_table(self.multi_table, result["headers"], result["rows"],
                         log=self.multi_log)
        ok = len(result["rows"]) - len(result["errors"])
        self._log(self.multi_log, f"转换完成：成功 {ok} 行，失败 {len(result['errors'])} 行。")
        errors = result["errors"]
        if errors:
            details = "\n".join(f"  ✗ {e['code']}: {e['error']}" for e in errors[:100])
            self._log(self.multi_log, details)
            if len(errors) > 100:
                self._log(self.multi_log, f"日志显示前 100 条失败明细，共 {len(errors)} 条。")
        self._log_query_speed(self.multi_log, len(result["rows"]), result["elapsed_seconds"],
                              "输入码")
        self.multi_export_btn.setEnabled(True)

    def _on_multi_failed(self, msg: str) -> None:
        self.multi_query_btn.setEnabled(True)
        self.multi_progress.setVisible(False)
        self._log(self.multi_log, f"转换出错：{msg}")
        QMessageBox.critical(self, "转换失败", msg)

    def _on_multi_export(self) -> None:
        if not self._multi_result:
            return
        fmt = self.multi_format.currentText()
        headers = self._multi_result["headers"]
        rows = self._multi_result["rows"]
        default = str(self.output_dir / f"多码转换_{_ts()}.{fmt}")
        file_filter = "Excel 文件 (*.xlsx)" if fmt == "xlsx" else "CSV 文件 (*.csv)"
        path, _ = QFileDialog.getSaveFileName(self, "导出结果", default, file_filter)
        if not path:
            return
        target = Path(self._ensure_suffix(path, f".{fmt}"))
        self._start_export([(target, [("多码转换", headers, rows)])], fmt, target,
                           self.multi_export_btn, self.multi_query_btn, self.multi_log)

    # ---------------- 自定义查询 ----------------
    def _custom_fields(self) -> list[str]:
        table = self.registry.get_table(self.custom_table_combo.currentText())
        return self.registry.useful_fields(table, True) if table else []

    def _on_custom_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入查找文件", str(self.output_dir), "表格文件 (*.xlsx *.csv)")
        if not path:
            return
        self.custom_import_btn.setEnabled(False)
        worker = Worker(make_import_task(
            path, self.config["app"].get("sn_aliases", {})))
        worker.finished_ok.connect(self._on_custom_import_done)
        worker.failed.connect(self._on_custom_import_failed)
        self._start_worker(worker)

    def _on_custom_import_done(self, result) -> None:
        self.custom_import_btn.setEnabled(True)
        headers, rows = result
        self._custom_file = (headers, rows)
        self._custom_loaded_table = None
        ncols = len(headers)
        nrows = len(rows)
        msg = (f"已导入文件（{ncols} 列 × {nrows} 行）。\n"
               "请点击「加载列配置」，再选择“查找字段”来确定用文件的哪一列查找。")
        self._log(self.custom_log, f"已导入文件：{ncols} 列 × {nrows} 行，列："
                                   + ", ".join(str(h) for h in headers if h))
        QMessageBox.information(self, "导入完成", msg)

    def _on_custom_import_failed(self, msg: str) -> None:
        self.custom_import_btn.setEnabled(True)
        QMessageBox.warning(self, "导入失败", msg)

    def _filter_custom_output(self, text: str) -> None:
        t = text.lower()
        for i in range(self.custom_output_list.count()):
            item = self.custom_output_list.item(i)
            item.setHidden(t not in item.text().lower())

    def _on_custom_load(self) -> None:
        table_name = self.custom_table_combo.currentText()
        fields = self._custom_fields()
        if not fields:
            QMessageBox.warning(self, "提示", "请先选择数据表。")
            return

        # 查找字段：导入文件的标题列（若有导入文件）
        self.custom_lookup_combo.blockSignals(True)
        self.custom_lookup_combo.clear()
        if self._custom_file is not None:
            headers, _ = self._custom_file
            self.custom_lookup_combo.addItems([str(h) for h in headers if h])
        self.custom_lookup_combo.blockSignals(False)

        # 映射字段：数据表字段（可编辑 + 自动补全搜索）
        self.custom_map_combo.blockSignals(True)
        self.custom_map_combo.clear()
        self.custom_map_combo.addItems(fields)
        self.custom_map_combo.blockSignals(False)
        self.custom_map_combo.setEditable(True)
        completer = QCompleter(fields, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.custom_map_combo.setCompleter(completer)
        self.custom_map_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)

        # 查询字段勾选列表
        self.custom_output_list.clear()
        for f in fields:
            item = QListWidgetItem(f)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.custom_output_list.addItem(item)
        self.custom_output_filter.clear()
        self._custom_loaded_table = table_name

        self._log(self.custom_log, f"已加载 {table_name} 的 {len(fields)} 个字段。")

    def _on_custom_query(self) -> None:
        table_name = self.custom_table_combo.currentText()
        if table_name != self._custom_loaded_table:
            QMessageBox.warning(self, "提示", "请为当前数据表和导入文件重新加载列配置。")
            return
        map_field = self.custom_map_combo.currentText().strip()
        if not map_field:
            QMessageBox.warning(self, "提示", "请先点击「加载列配置」并选择映射字段。")
            return
        fields = self._custom_fields()
        if map_field not in fields:
            QMessageBox.warning(self, "提示", f"映射字段“{map_field}”不是该表的有效字段，请从下拉列表中选择。")
            return
        output_fields: list[str] = []
        for i in range(self.custom_output_list.count()):
            item = self.custom_output_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                output_fields.append(item.text())
        if not output_fields:
            QMessageBox.warning(self, "提示", "请至少勾选一个要查询的字段。")
            return

        # 确定查找码：有导入文件且选择了“查找字段”则用文件对应列，否则用手动输入
        if self._custom_file is not None and self.custom_lookup_combo.currentText():
            headers, rows = self._custom_file
            file_header = self.custom_lookup_combo.currentText()
            col_idx = find_column_by_header(headers, file_header)
            if col_idx is None:
                QMessageBox.warning(self, "提示", f"未找到文件列“{file_header}”。")
                return
            codes = [str(r[col_idx]).strip() for r in rows
                     if col_idx < len(r) and r[col_idx] not in (None, "")
                     and str(r[col_idx]).strip()]
            if not codes:
                QMessageBox.warning(self, "提示", f"文件列“{file_header}”中没有数据。")
                return
        else:
            codes = [ln.strip() for ln in self.custom_codes.toPlainText().splitlines() if ln.strip()]
            if not codes:
                QMessageBox.warning(self, "提示", "请先输入或导入查找码。")
                return

        keep_latest = self.custom_keep_latest.isChecked()
        conn = self.config["connection"]
        timeout = int(self.config["app"].get("query_timeout", 600))
        self._custom_cancel_event = threading.Event()

        self.custom_query_btn.setEnabled(False)
        self.custom_export_btn.setEnabled(False)
        self.custom_cancel_btn.setVisible(True)
        self.custom_progress.setVisible(True)
        self.custom_progress.setRange(0, len(codes))
        self._log(self.custom_log, f"开始自定义查询：{table_name}，共 {len(codes)} 个码……")

        worker = Worker(make_custom_query_task(
            conn, timeout, table_name, map_field, output_fields, codes, keep_latest,
            cancel_event=self._custom_cancel_event, date_epoch=self._date_epoch()))
        worker.progress.connect(self._on_custom_progress)
        worker.finished_ok.connect(self._on_custom_done)
        worker.failed.connect(self._on_custom_failed)
        worker.cancelled.connect(self._on_custom_cancelled)
        self._start_worker(worker)

    def _on_custom_progress(self, cur: int, total: int, msg: str) -> None:
        if total <= 0:
            self.custom_progress.setRange(0, 0)
            self._log(self.custom_log, msg)
        else:
            self.custom_progress.setRange(0, total)
            self.custom_progress.setValue(cur)
            self.custom_progress.setFormat(f"{msg}（{cur}/{total}）")

    def _on_custom_done(self, result: dict) -> None:
        self.custom_query_btn.setEnabled(True)
        self.custom_cancel_btn.setVisible(False)
        self.custom_progress.setVisible(False)
        self._custom_result = result
        self._fill_table(self.custom_table, result["headers"], result["rows"],
                         log=self.custom_log)
        ok = len(result["rows"]) - len(result["errors"])
        self._log(self.custom_log, f"查询完成：结果 {ok} 行，失败 {len(result['errors'])} 个码。")
        for err in result["errors"]:
            self._log(self.custom_log, f"  ✗ {err['code']}: {err['error']}")
        self._log_query_speed(self.custom_log, result["input_count"], result["elapsed_seconds"],
                              "输入码")
        self.custom_export_btn.setEnabled(True)

    def _on_custom_failed(self, msg: str) -> None:
        self.custom_query_btn.setEnabled(True)
        self.custom_cancel_btn.setVisible(False)
        self.custom_progress.setVisible(False)
        self._log(self.custom_log, f"查询出错：{msg}")
        QMessageBox.critical(self, "查询失败", msg)

    def _on_custom_cancel(self) -> None:
        if self._custom_cancel_event is not None:
            self._custom_cancel_event.set()
        self._log(self.custom_log, "正在取消查询…")

    def _on_custom_cancelled(self) -> None:
        self.custom_query_btn.setEnabled(True)
        self.custom_cancel_btn.setVisible(False)
        self.custom_progress.setVisible(False)
        self._log(self.custom_log, "查询已取消。")

    def _on_custom_export(self) -> None:
        if not self._custom_result:
            return
        headers = self._custom_result["headers"]
        rows = self._custom_result["rows"]
        default = str(self.output_dir / f"自定义查询_{_ts()}.xlsx")
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "导出结果", default, "Excel 文件 (*.xlsx);;CSV 文件 (*.csv)")
        if not path:
            return
        existing_suffix = Path(path).suffix.lower()
        suffix = ".csv" if existing_suffix == ".csv" or "*.csv" in selected_filter else ".xlsx"
        if suffix == ".csv" and existing_suffix == ".xlsx":
            target = Path(path).with_suffix(suffix)
        else:
            target = Path(self._ensure_suffix(path, suffix))
        self._start_export([(target, [("自定义查询", headers, rows)])], suffix[1:], target,
                           self.custom_export_btn, self.custom_query_btn, self.custom_log)

    # ---------------- 时间范围查询 ----------------
    def _selected_tables(self) -> list[str]:
        names = []
        for i in range(self.table_list.count()):
            item = self.table_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                names.append(item.text())
        return names

    def _on_time_query(self) -> None:
        tables = self._selected_tables()
        if not tables:
            QMessageBox.warning(self, "提示", "请先勾选要查询的数据表。")
            return
        start = self.time_start.dateTime().toPython()
        end = self.time_end.dateTime().toPython()
        if start >= end:
            QMessageBox.warning(self, "提示", "开始时间必须早于结束时间。")
            return
        sn_filter = self.sn_filter.text().strip() or None
        include_all = self.time_include_all.isChecked()
        max_rows = int(self.config["app"].get("max_rows", 0))
        conn = self.config["connection"]
        timeout = int(self.config["app"].get("query_timeout", 600))
        save_dir = self._time_save_dir_for_run()
        self._time_save_dir_current = save_dir
        save_format = self.time_format.currentText()

        self.time_query_btn.setEnabled(False)
        self.time_export_btn.setEnabled(False)
        self.time_progress.setVisible(True)
        self.time_progress.setRange(0, max(1, len(tables)))
        self.time_progress.setValue(0)
        self._log(self.time_log, f"开始时间范围查询：{len(tables)} 张表，"
                                 f"逐表保存到：{save_dir}（{save_format}）")

        worker = Worker(make_time_task(
            conn, timeout, self.registry, tables, start, end, sn_filter,
            include_all, max_rows, self._date_epoch(),
            save_dir=str(save_dir), save_format=save_format))
        worker.progress.connect(self._on_time_progress)
        worker.finished_ok.connect(self._on_time_done)
        worker.failed.connect(self._on_time_failed)
        self._start_worker(worker)

    def _on_time_progress(self, cur: int, total: int, msg: str) -> None:
        if total <= 0:
            self.time_progress.setRange(0, 0)
            self.time_progress.setFormat(msg)
        else:
            self.time_progress.setRange(0, total)
            self.time_progress.setValue(cur)
            self.time_progress.setFormat(f"{msg}（{cur}/{total}）")

    def _on_time_done(self, result: dict) -> None:
        self.time_query_btn.setEnabled(True)
        self.time_progress.setVisible(False)
        self._time_result = result
        self.preview_combo.blockSignals(True)
        self.preview_combo.clear()
        for t in result["tables"]:
            suffix = "（已截断到上限）" if t.get("truncated") else ""
            self.preview_combo.addItem(f"{t['name']} — {len(t['rows'])} 行{suffix}", t["name"])
        self.preview_combo.blockSignals(False)

        for t in result["tables"]:
            msg = f"  ✓ {t['name']}: {len(t['rows'])} 行"
            if t.get("truncated"):
                msg += "（超过行数上限，已截断）"
            self._log(self.time_log, msg)
            dropped = t.get("dropped") or []
            if dropped:
                self._log(self.time_log,
                          f"     已剔除全空字段（{len(dropped)} 个）：{', '.join(dropped)}")
        for err in result["errors"]:
            self._log(self.time_log, f"  ✗ {err['table']}: {err['error']}")
        saved_count = sum(t.get("saved", False) for t in result["tables"])
        if saved_count:
            self._log(self.time_log,
                      f"已保存 {saved_count} 张表到：{self._time_save_dir_current or self._time_save_dir()}")
        self._log(self.time_log, "查询完成。")
        self._log_query_speed(self.time_log, sum(len(t["rows"]) for t in result["tables"]),
                              result["elapsed_seconds"], "返回的数据行")
        self.time_export_btn.setEnabled(bool(result["tables"]))
        if result["tables"]:
            self._on_preview_changed()
        else:
            self._fill_time_table([], [])

    def _on_time_failed(self, msg: str) -> None:
        self.time_query_btn.setEnabled(True)
        self.time_progress.setVisible(False)
        self._log(self.time_log, f"查询出错：{msg}")
        QMessageBox.critical(self, "查询失败", msg)

    def _on_preview_changed(self) -> None:
        if not self._time_result:
            return
        name = self.preview_combo.currentData()
        if not name:
            return
        for t in self._time_result["tables"]:
            if t["name"] == name:
                self._fill_time_table(t["headers"], t["rows"])
                break

    def _fill_time_table(self, headers: list[str], rows: list[list]) -> None:
        self.time_table.clear()
        self.time_table.setColumnCount(len(headers))
        self.time_table.setHorizontalHeaderLabels([str(h) for h in headers])
        shown = rows[:PREVIEW_ROW_CAP]
        self.time_table.setRowCount(len(shown))
        for r, row in enumerate(shown):
            for c, v in enumerate(row):
                text = "" if v is None else str(v)
                self.time_table.setItem(r, c, QTableWidgetItem(text))

    def _on_time_export(self) -> None:
        if not self._time_result:
            return
        tables = self._time_result["tables"]
        fmt = self.time_format.currentText()
        ts = _ts()
        if fmt == "xlsx" and len(tables) == 1:
            t = tables[0]
            default = str(self.output_dir / f"{exporter.safe_filename(t['name'])}_{ts}.xlsx")
            path, _ = QFileDialog.getSaveFileName(
                self, "导出结果", default, "Excel 文件 (*.xlsx)")
            if not path:
                return
            target = Path(self._ensure_suffix(path, ".xlsx"))
            jobs = [(target, [(t["name"], t["headers"], t["rows"])])]
        else:
            folder = QFileDialog.getExistingDirectory(self, "选择保存文件夹", str(self.output_dir))
            if not folder:
                return
            target = Path(folder)
            name_suffix = f"_{ts}.xlsx" if fmt == "xlsx" else ".csv"
            jobs = [(target / f"{exporter.safe_filename(t['name'])}{name_suffix}",
                     [(t["name"], t["headers"], t["rows"])]) for t in tables]
        self._start_export(jobs, fmt, target, self.time_export_btn, self.time_query_btn, self.time_log)

    def closeEvent(self, event) -> None:  # noqa: N802
        if any(worker.isRunning() for worker in self._workers):
            event.ignore()
            QMessageBox.information(self, "任务进行中", "请等待当前查询、导入或导出完成后再关闭程序。")
            return
        super().closeEvent(event)
