# -*- coding: utf-8 -*-
"""设置对话框：配置 SQL Server 连接（写入 config.json）。"""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from config.defaults import COMMON_DRIVERS
from .workers import Worker, make_test_task


class SettingsDialog(QDialog):
    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置 - 数据库连接")
        self.setMinimumWidth(500)
        self._cfg = copy.deepcopy(config)
        self._worker: Worker | None = None
        self._build_ui()
        self._load_to_ui()

    # ---- UI ----
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        hlay = QHBoxLayout(header)
        hlay.setContentsMargins(24, 16, 24, 16)
        title = QLabel("数据库连接设置")
        title.setObjectName("appTitle")
        hlay.addWidget(title)
        root.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(24, 20, 24, 20)
        body.setSpacing(12)
        root.addLayout(body)

        card = QFrame()
        card.setObjectName("card")
        form = QFormLayout(card)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.driver = QComboBox()
        self.driver.setEditable(True)
        self.driver.addItems(COMMON_DRIVERS)
        self.server = QLineEdit()
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.database = QLineEdit()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 300)
        self.timeout.setSuffix(" 秒")

        self.trusted = QCheckBox("使用 Windows 集成认证（忽略用户名/密码）")
        self.encrypt = QCheckBox("加密连接")
        self.trust_cert = QCheckBox("信任服务器证书")

        driver_box = QWidget()
        driver_lay = QHBoxLayout(driver_box)
        driver_lay.setContentsMargins(0, 0, 0, 0)
        driver_lay.setSpacing(8)
        driver_lay.addWidget(self.driver, 1)
        self.detect_btn = QPushButton("检测本机驱动")
        self.detect_btn.setObjectName("ghost")
        self.detect_btn.clicked.connect(self._on_detect_drivers)
        driver_lay.addWidget(self.detect_btn)

        form.addRow("ODBC 驱动", driver_box)
        form.addRow("服务器 IP", self.server)
        form.addRow("端口", self.port)
        form.addRow("数据库名", self.database)
        form.addRow("用户名", self.username)
        form.addRow("密码", self.password)
        form.addRow("连接超时", self.timeout)
        form.addRow("", self.trusted)
        form.addRow("", self.encrypt)
        form.addRow("", self.trust_cert)
        body.addWidget(card)

        test_row = QHBoxLayout()
        test_row.setSpacing(10)
        self.test_btn = QPushButton("测试连接")
        self.test_btn.setObjectName("secondary")
        self.test_btn.clicked.connect(self._on_test)
        self.test_label = QLabel("")
        self.test_label.setWordWrap(True)
        test_row.addWidget(self.test_btn)
        test_row.addWidget(self.test_label, 1)
        body.addLayout(test_row)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        save_btn.setText("保存")
        save_btn.setObjectName("primary")
        cancel_btn = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_btn.setText("取消")
        cancel_btn.setObjectName("secondary")
        self.buttons.accepted.connect(self._on_save)
        self.buttons.rejected.connect(self.reject)
        body.addWidget(self.buttons)

    def _load_to_ui(self) -> None:
        c = self._cfg["connection"]
        self.driver.setCurrentText(str(c.get("driver", "")))
        self.server.setText(str(c.get("server", "")))
        self.port.setValue(int(c.get("port", 1433)))
        self.database.setText(str(c.get("database", "")))
        self.username.setText(str(c.get("username", "")))
        self.password.setText(str(c.get("password", "")))
        self.timeout.setValue(int(c.get("connect_timeout", 15)))
        self.trusted.setChecked(bool(c.get("trusted_connection", False)))
        self.encrypt.setChecked(bool(c.get("encrypt", False)))
        self.trust_cert.setChecked(bool(c.get("trust_server_certificate", True)))

    def _collect(self) -> dict:
        c = self._cfg["connection"]
        c["driver"] = self.driver.currentText().strip()
        c["server"] = self.server.text().strip()
        c["port"] = self.port.value()
        c["database"] = self.database.text().strip()
        c["username"] = self.username.text().strip()
        c["password"] = self.password.text()
        c["connect_timeout"] = self.timeout.value()
        c["trusted_connection"] = self.trusted.isChecked()
        c["encrypt"] = self.encrypt.isChecked()
        c["trust_server_certificate"] = self.trust_cert.isChecked()
        return self._cfg

    # ---- slots ----
    def _on_save(self) -> None:
        cfg = self._collect()
        if not cfg["connection"]["server"]:
            QMessageBox.warning(self, "提示", "请填写服务器 IP。")
            return
        if not cfg["connection"]["database"]:
            QMessageBox.warning(self, "提示", "请填写数据库名。")
            return
        self._result_config = cfg
        self.accept()

    def _on_test(self) -> None:
        if self._worker is not None:
            return
        cfg = self._collect()
        self.test_btn.setEnabled(False)
        self.test_label.setText("正在连接……")
        self.test_label.setStyleSheet("color: #8A94A6;")
        self.buttons.setEnabled(False)
        self._worker = Worker(make_test_task(dict(cfg["connection"])))
        self._worker.finished_ok.connect(self._on_test_done)
        self._worker.failed.connect(self._on_test_failed)
        self._worker.finished.connect(self._on_test_finished)
        self._worker.start()

    @Slot()
    def _on_test_finished(self) -> None:
        worker = self._worker
        self._worker = None
        worker.deleteLater()
        self.buttons.setEnabled(True)
        self.test_btn.setEnabled(True)

    def _on_detect_drivers(self) -> None:
        from db.connection import DbError, list_odbc_drivers
        try:
            drivers = list_odbc_drivers()
        except DbError as exc:
            QMessageBox.warning(self, "检测失败", str(exc))
            return
        if not drivers:
            QMessageBox.warning(
                self, "检测结果",
                "未检测到任何 ODBC 驱动。\n请在目标电脑安装“ODBC Driver 17/18 for SQL Server”。")
            return
        current = self.driver.currentText().strip()
        self.driver.clear()
        self.driver.addItems(drivers)
        if current and current in drivers:
            self.driver.setCurrentText(current)
        else:
            for pref in ("ODBC Driver 18", "ODBC Driver 17", "ODBC Driver 13"):
                match = next((d for d in drivers if d.startswith(pref)), None)
                if match:
                    self.driver.setCurrentText(match)
                    break
        QMessageBox.information(
            self, "检测完成", f"检测到 {len(drivers)} 个驱动：\n" + "\n".join(drivers))

    @Slot(object)
    def _on_test_done(self, result) -> None:
        ok, msg = result
        if ok:
            self.test_label.setText("连接成功")
            self.test_label.setStyleSheet("color: #1FA96E;")
        else:
            self.test_label.setText("连接失败")
            self.test_label.setStyleSheet("color: #E15B64;")
            QMessageBox.critical(self, "连接失败", msg)

    @Slot(str)
    def _on_test_failed(self, msg: str) -> None:
        self.test_label.setText("连接失败")
        self.test_label.setStyleSheet("color: #E15B64;")
        QMessageBox.critical(self, "连接失败", msg)

    def result_config(self) -> dict:
        return getattr(self, "_result_config", self._cfg)

    def done(self, result: int) -> None:
        if self._worker is None:
            super().done(result)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker is not None:
            event.ignore()
            return
        super().closeEvent(event)
