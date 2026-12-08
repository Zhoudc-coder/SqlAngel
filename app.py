# -*- coding: utf-8 -*-
"""入口：单实例锁 + QApplication + MainWindow。

config.json 与程序同目录；不存在时用默认值生成。
data/ 目录（tables.json、bin_mapping.json）与程序同目录，需一并打包。
"""
from __future__ import annotations

import sys
from pathlib import Path


def _resolve_dirs() -> tuple[Path, Path]:
    if getattr(sys, "frozen", False):
        program_dir = Path(sys.executable).resolve().parent
    else:
        program_dir = Path(__file__).resolve().parent
    return program_dir, program_dir / "data"


def main() -> int:
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    program_dir, _ = _resolve_dirs()
    config_path = program_dir / "config.json"

    from config.defaults import build_default_config
    from config.schema import load_config, save_config

    if not config_path.exists():
        save_config(build_default_config(), config_path)
    try:
        config = load_config(config_path)
    except Exception as exc:  # noqa: BLE001
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "启动失败", f"配置文件加载失败：\n{exc}")
        return 1

    app = QApplication(sys.argv)
    app.setApplicationName("数据直连查询程序")

    from gui.style import APP_QSS
    app.setStyleSheet(APP_QSS)

    work_root = program_dir
    lock = QLockFile(str(work_root / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None, "已有一个实例", "已有一个实例在运行，请先关闭。")
        return 1

    output_dir = Path(config["app"].get("output_dir") or (program_dir / "output"))
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        QMessageBox.critical(None, "启动失败", f"无法创建导出目录 {output_dir}：\n{exc}")
        return 1

    from core.registry import get_registry
    try:
        registry = get_registry()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(None, "启动失败", f"数据资产加载失败：\n{exc}")
        return 1

    from gui.main_window import MainWindow
    window = MainWindow(config, config_path, output_dir, registry)
    window.show()
    exit_code = app.exec()
    lock.unlock()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
