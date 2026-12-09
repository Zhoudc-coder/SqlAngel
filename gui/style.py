# -*- coding: utf-8 -*-
"""全局样式表：明亮、简约、多彩（全部为浅色/柔和色，无深色）。"""
from __future__ import annotations

APP_QSS = """
* {
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", "Helvetica Neue", sans-serif;
}

QMainWindow, QDialog {
    background: #F3F6FB;
}

QWidget {
    color: #3A4455;
    font-size: 13px;
}

QToolTip {
    background: #FFFFFF;
    color: #3A4455;
    border: 1px solid #E0E7F2;
    padding: 5px 8px;
}

/* ---------------- 顶部标题栏 ---------------- */
QFrame#header {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #EAF2FF, stop:0.55 #F0F5FE, stop:1 #F3F6FB);
    border-bottom: 1px solid #E3EAF5;
}
QLabel#appTitle {
    font-size: 20px;
    font-weight: 700;
    color: #2F6FED;
}
QLabel#appSubtitle {
    font-size: 12px;
    color: #8A94A6;
}

/* ---------------- 卡片（左侧彩色条增强层次感） ---------------- */
QFrame#card {
    background: #FFFFFF;
    border: 1px solid #E7EDF6;
    border-left: 4px solid #C9D3E5;
    border-radius: 12px;
}
QFrame#card[accent="blue"]   { border-left: 4px solid #2F6FED; }
QFrame#card[accent="green"]  { border-left: 4px solid #1FA96E; }
QFrame#card[accent="orange"] { border-left: 4px solid #F08C3C; }
QFrame#card[accent="purple"] { border-left: 4px solid #6F5FD6; }
QFrame#card[accent="teal"]   { border-left: 4px solid #0E9FB0; }
QLabel[cardTitle="true"] {
    font-size: 15px;
    font-weight: 700;
}
QLabel[cardTitle="true"][accent="blue"]   { color: #2F6FED; }
QLabel[cardTitle="true"][accent="green"]  { color: #1FA96E; }
QLabel[cardTitle="true"][accent="orange"] { color: #E8872E; }
QLabel[cardTitle="true"][accent="purple"] { color: #6F5FD6; }
QLabel[cardTitle="true"][accent="teal"]   { color: #0E9FB0; }

QLabel[hint="true"] {
    color: #8A94A6;
    font-size: 12px;
}

/* ---------------- 彩色横幅 ---------------- */
QLabel[banner="blue"] {
    background: #EAF2FF; color: #2F6FED;
    border-left: 4px solid #2F6FED;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="green"] {
    background: #E5F7EF; color: #1FA96E;
    border-left: 4px solid #1FA96E;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="orange"] {
    background: #FFF3E3; color: #E8872E;
    border-left: 4px solid #F08C3C;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="purple"] {
    background: #F0EEFC; color: #6F5FD6;
    border-left: 4px solid #6F5FD6;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}

/* ---------------- 按钮 ---------------- */
QPushButton {
    border-radius: 8px;
    padding: 8px 20px;
    font-weight: 600;
}
QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #6AA7FF, stop:1 #4C8DFF);
    color: #FFFFFF;
    border: 1px solid #3F7EEF;
    border-radius: 8px;
    padding: 9px 26px;
}
QPushButton#primary:hover    { background: #4C8DFF; }
QPushButton#primary:pressed  { background: #3F7EEF; }
QPushButton#primary:disabled { background: #C9DBF8; color: #F2F6FD; border-color: #C9DBF8; }

QPushButton#secondary {
    background: #FFFFFF;
    color: #2F6FED;
    border: 1px solid #CBD8F0;
}
QPushButton#secondary:hover {
    background: #F2F7FF;
    border-color: #4C8DFF;
}
QPushButton#secondary:pressed { background: #E4EEFC; }
QPushButton#secondary:disabled {
    background: #FAFBFD; color: #B9C4D6; border-color: #E3EAF5;
}

QPushButton#ghost {
    background: rgba(255, 255, 255, 0.72);
    color: #5B6B82;
    border: 1px solid #DCE4F0;
}
QPushButton#ghost:hover {
    background: #FFFFFF;
    color: #2F6FED;
    border-color: #4C8DFF;
}

/* ---------------- 输入控件 ---------------- */
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDateTimeEdit, QListWidget {
    background: #FFFFFF;
    border: 1px solid #DDE5F1;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #4C8DFF;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDateTimeEdit:focus {
    border: 1px solid #4C8DFF;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled {
    background: #F5F7FB; color: #A6B0C0;
}
QComboBox::drop-down {
    border: none;
    width: 26px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #DDE5F1;
    border-radius: 8px;
    selection-background-color: #EAF2FF;
    selection-color: #2F6FED;
    padding: 4px;
}
QDateTimeEdit::drop-down, QSpinBox::up-button, QSpinBox::down-button {
    border: none;
    width: 20px;
    background: transparent;
}

/* ---------------- 复选框 ---------------- */
QCheckBox {
    spacing: 8px;
    color: #3A4455;
}

/* ---------------- 标签页 ---------------- */
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar {
    background: transparent;
}
QTabBar::tab {
    background: #E9EEF6;
    color: #7A8494;
    padding: 8px 24px;
    margin-right: 8px;
    border-radius: 16px;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background: #DCE6F5;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #63A2FF, stop:1 #4C8DFF);
    color: #FFFFFF;
}

/* ---------------- 表格 ---------------- */
QTableWidget, QTableView {
    background: #FFFFFF;
    border: 1px solid #E7EDF6;
    border-radius: 8px;
    gridline-color: #EFF3F9;
    alternate-background-color: #F7FAFE;
}
QHeaderView::section {
    background: #EFF4FB;
    border: none;
    border-right: 1px solid #E3EAF5;
    border-bottom: 1px solid #E3EAF5;
    padding: 8px;
    font-weight: 600;
    color: #5B6B82;
}
QTableWidget::item {
    padding: 4px 6px;
}

/* ---------------- 列表 ---------------- */
QListWidget::item {
    padding: 6px 10px;
    border-radius: 6px;
}
QListWidget::item:hover {
    background: #F2F7FF;
}
QListWidget::item:selected {
    background: #EAF2FF;
    color: #2F6FED;
}

/* ---------------- 进度条 ---------------- */
QProgressBar {
    background: #E3EAF5;
    border: 1px solid #C9D3E5;
    border-radius: 10px;
    height: 20px;
    text-align: center;
    color: #2F6FED;
    font-size: 12px;
    font-weight: 700;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #63A2FF, stop:1 #4C8DFF);
    border-radius: 9px;
}

/* ---------------- 分组框 ---------------- */
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #E7EDF6;
    border-radius: 10px;
    margin-top: 12px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: #5B6B82;
    font-weight: 600;
}

/* ---------------- 滚动条 ---------------- */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #D5DEEA;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #BCCBE0; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: #D5DEEA;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: #BCCBE0; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""
