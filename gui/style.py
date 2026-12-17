# -*- coding: utf-8 -*-
"""全局样式表：明亮、专业、卡片化；模块边界醒目，配色活泼不沉闷。"""
from __future__ import annotations

APP_QSS = """
/* ==================== 基础 ==================== */
* {
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", "Noto Sans CJK SC", sans-serif;
}
QMainWindow, QDialog {
    background: #EDF2FA;
}
QWidget {
    color: #22314C;
    font-size: 13px;
}
QToolTip {
    background: #FFFFFF;
    color: #22314C;
    border: 1px solid #C9D8EE;
    border-radius: 6px;
    padding: 6px 9px;
}

/* ==================== 顶部品牌栏 ==================== */
QFrame#header {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #FFFFFF, stop:0.55 #F5F9FF, stop:1 #E7F0FF);
    border-bottom: 1px solid #D3E1F5;
}
QLabel#appLogo {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #5B97FF, stop:1 #2F6BFF);
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 800;
    border-radius: 12px;
}
QLabel#appTitle {
    font-size: 21px;
    font-weight: 800;
    color: #16376A;
}
QLabel#appSubtitle {
    font-size: 12px;
    color: #6B7A90;
}

/* ==================== 卡片（醒目边界：彩色左边条 + 彩色标题栏） ==================== */
QFrame#card {
    background: #FFFFFF;
    border: 1px solid #C9D8EC;
    border-radius: 14px;
}
QFrame#card[accent="blue"]   { border-left: 4px solid #2F6BFF; }
QFrame#card[accent="green"]  { border-left: 4px solid #12B76A; }
QFrame#card[accent="orange"] { border-left: 4px solid #F79009; }
QFrame#card[accent="purple"] { border-left: 4px solid #7A5AF8; }
QFrame#card[accent="teal"]   { border-left: 4px solid #06AED4; }

QFrame#cardHead {
    border-top-left-radius: 10px;
    border-top-right-radius: 13px;
}
QFrame#cardHead[accent="blue"]   { background: #EAF2FF; border-bottom: 1px solid #D2E3FF; }
QFrame#cardHead[accent="green"]  { background: #E6F8F0; border-bottom: 1px solid #C6EEDB; }
QFrame#cardHead[accent="orange"] { background: #FFF3E2; border-bottom: 1px solid #FFE2BF; }
QFrame#cardHead[accent="purple"] { background: #F0EDFE; border-bottom: 1px solid #DED6FB; }
QFrame#cardHead[accent="teal"]   { background: #E4F8FB; border-bottom: 1px solid #C4EEF4; }
QFrame#cardHead[fullCard="true"] {
    border-bottom: none;
    border-bottom-left-radius: 10px;
    border-bottom-right-radius: 13px;
}

QLabel[cardTitle="true"] {
    font-size: 15px;
    font-weight: 800;
}
QLabel[cardTitle="true"][accent="blue"]   { color: #1D4ED8; }
QLabel[cardTitle="true"][accent="green"]  { color: #0E9F6E; }
QLabel[cardTitle="true"][accent="orange"] { color: #B86200; }
QLabel[cardTitle="true"][accent="purple"] { color: #5B3FD6; }
QLabel[cardTitle="true"][accent="teal"]   { color: #0789A0; }

QLabel[hint="true"] {
    color: #7C8AA3;
    font-size: 12px;
}

/* ==================== 横幅 ==================== */
QLabel[banner="blue"] {
    background: #EAF2FF; color: #1D4ED8;
    border: 1px solid #D2E3FF; border-left: 4px solid #2F6BFF;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="green"] {
    background: #E6F8F0; color: #0E9F6E;
    border: 1px solid #C6EEDB; border-left: 4px solid #12B76A;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="orange"] {
    background: #FFF3E2; color: #B86200;
    border: 1px solid #FFE2BF; border-left: 4px solid #F79009;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="purple"] {
    background: #F0EDFE; color: #5B3FD6;
    border: 1px solid #DED6FB; border-left: 4px solid #7A5AF8;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}
QLabel[banner="teal"] {
    background: #E4F8FB; color: #0789A0;
    border: 1px solid #C4EEF4; border-left: 4px solid #06AED4;
    border-radius: 10px; padding: 11px 16px; font-size: 13px; font-weight: 600;
}

/* ==================== 按钮 ==================== */
QPushButton {
    border-radius: 9px;
    padding: 8px 20px;
    font-weight: 700;
    font-size: 13px;
}
QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5B97FF, stop:1 #2F6BFF);
    color: #FFFFFF;
    border: 1px solid #2563EB;
    padding: 9px 26px;
}
QPushButton#primary:hover  { background: #3D7BF2; border-color: #1D4ED8; }
QPushButton#primary:pressed{ background: #1D4ED8; }
QPushButton#primary:disabled {
    background: #C3D6F6; color: #F5F9FF; border-color: #C3D6F6;
}

QPushButton#secondary {
    background: #FFFFFF;
    color: #2F6BFF;
    border: 1px solid #C4D6F2;
}
QPushButton#secondary:hover { background: #F1F7FF; border-color: #5B97FF; }
QPushButton#secondary:pressed { background: #E3EEFF; }
QPushButton#secondary:disabled {
    background: #F7FAFE; color: #B6C2D6; border-color: #E1E9F5;
}

QPushButton#ghost {
    background: rgba(255, 255, 255, 0.85);
    color: #4A5A76;
    border: 1px solid #D2DEF1;
}
QPushButton#ghost:hover {
    background: #FFFFFF; color: #2F6BFF; border-color: #5B97FF;
}
QPushButton#ghost:pressed { background: #EAF2FF; }

/* ==================== 输入控件 ==================== */
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDateTimeEdit, QListWidget {
    background: #FFFFFF;
    border: 1px solid #CFDCF0;
    border-radius: 9px;
    padding: 7px 10px;
    selection-background-color: #2F6BFF;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDateTimeEdit:focus {
    border: 2px solid #2F6BFF;
    padding: 6px 9px;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled,
QDateTimeEdit:disabled, QSpinBox:disabled {
    background: #F5F7FB; color: #A6B0C0;
}
QComboBox::drop-down {
    border: none;
    width: 26px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #CFDCF0;
    border-radius: 8px;
    selection-background-color: #EAF2FF;
    selection-color: #1D4ED8;
    padding: 4px;
}
QDateTimeEdit {
    background: #F4F8FF;
    border: 1px solid #BDD2F2;
}
QDateTimeEdit::drop-down, QSpinBox::up-button, QSpinBox::down-button {
    border: none;
    width: 20px;
    background: transparent;
}

/* 标题行中的控件保留字号，只收紧内边距。 */
QFrame#cardHead[fullCard="false"] QPushButton {
    padding: 5px 14px;
}
QFrame#cardHead QLineEdit, QFrame#cardHead QComboBox, QFrame#cardHead QDateTimeEdit {
    padding: 4px 10px;
}
QFrame#cardHead QLineEdit:focus, QFrame#cardHead QComboBox:focus, QFrame#cardHead QDateTimeEdit:focus {
    padding: 3px 9px;
}

/* ==================== 复选框 ==================== */
QCheckBox {
    spacing: 8px;
    color: #22314C;
    font-weight: 600;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #C4D0E4;
    border-radius: 5px;
    background: #FFFFFF;
}
QCheckBox::indicator:hover   { border-color: #5B97FF; }
QCheckBox::indicator:checked { background: #2F6BFF; border-color: #2F6BFF; }

/* ==================== 标签页 ==================== */
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar {
    background: transparent;
}
QTabBar::tab {
    background: #E5ECF7;
    color: #5C6B85;
    padding: 9px 26px;
    margin-right: 8px;
    border: 1px solid #D8E3F3;
    border-radius: 18px;
    font-weight: 700;
    font-size: 13px;
}
QTabBar::tab:hover:!selected {
    background: #D9E6FA;
    color: #2F6BFF;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5B97FF, stop:1 #2F6BFF);
    color: #FFFFFF;
    border: 1px solid #2563EB;
}

/* ==================== 表格 ==================== */
QTableWidget, QTableView {
    background: #FFFFFF;
    border: 1px solid #D5E1F2;
    border-radius: 10px;
    gridline-color: #EDF2F9;
    alternate-background-color: #F7FAFE;
}
QHeaderView::section {
    background: #EEF4FC;
    border: none;
    border-right: 1px solid #DCE6F4;
    border-bottom: 1px solid #DCE6F4;
    padding: 8px;
    font-weight: 700;
    color: #435066;
}
QTableWidget::item {
    padding: 4px 6px;
}

/* ==================== 列表 ==================== */
QListWidget::item {
    padding: 6px 10px;
    border-radius: 6px;
}
QListWidget::item:hover {
    background: #F1F7FF;
}
QListWidget::item:selected {
    background: #E7F0FF;
    color: #1D4ED8;
}

/* ==================== 进度条 ==================== */
QProgressBar {
    background: #E1EAF6;
    border: 1px solid #C6D5EA;
    border-radius: 10px;
    height: 20px;
    text-align: center;
    color: #1D4ED8;
    font-size: 12px;
    font-weight: 700;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5B97FF, stop:1 #2F6BFF);
    border-radius: 9px;
}

/* ==================== 日志（深色控制台，专业感） ==================== */
QPlainTextEdit#logView {
    background: #1E293B;
    color: #D6E2F5;
    border: 1px solid #16213A;
    border-radius: 10px;
    padding: 8px 10px;
    font-family: "SF Mono", "Consolas", "Courier New", monospace;
    font-size: 12px;
    selection-background-color: #2F6BFF;
    placeholder-text-color: #64748B;
}

/* ==================== 分组框（设置对话框等） ==================== */
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #D5E1F2;
    border-radius: 12px;
    margin-top: 14px;
    padding: 14px 12px 10px 12px;
    font-weight: 700;
    color: #22314C;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: #1D4ED8;
}

/* ==================== 滚动条 ==================== */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #C6D3E6;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #A9BAD4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #C6D3E6;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: #A9BAD4; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""
