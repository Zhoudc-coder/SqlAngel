# -*- coding: utf-8 -*-
"""后台线程：把耗时的数据库查询放到 QThread，避免卡住界面。"""
from __future__ import annotations

from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QThread, Signal

from core import exporter
from core.bin_query import run_bin_query
from core.time_query import run_time_query
from core.multi_code import run_multi_code
from core.custom_query import run_custom_query
from core.multi_table import run_multi_table_query
from core.import_sn import read_table_file
from db.connection import DbClient, CancelledError, check_cancelled

ExportSheets = list[tuple[str, list[str], list[list]]]


class Worker(QThread):
    """通用后台任务线程。

    fn 需接受关键字参数 progress(current, total, message)。
    """
    progress = Signal(int, int, str)
    finished_ok = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:  # noqa: D401
        try:
            kwargs = dict(self._kwargs)
            kwargs.setdefault("progress", self._emit_progress)
            result = self._fn(*self._args, **kwargs)
            self.finished_ok.emit(result)
        except CancelledError:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _emit_progress(self, cur: int, total: int, msg: str) -> None:
        self.progress.emit(cur, total, msg)


def make_bin_task(conn_cfg: dict, query_timeout: int, registry, codes: list[str],
                  include_query_code: bool, date_epoch: str):
    def task(progress=None):
        started = perf_counter()
        client = DbClient(conn_cfg, query_timeout)
        client.connect()
        try:
            result = run_bin_query(client, registry, codes, include_query_code,
                                   date_epoch=date_epoch, progress=progress)
            result["elapsed_seconds"] = perf_counter() - started
            return result
        finally:
            client.close()
    return task


def make_time_task(conn_cfg: dict, query_timeout: int, registry, table_names: list[str],
                   start, end, sn_filter: str | None, include_all: bool,
                   max_rows: int, date_epoch: str,
                   save_dir: str | None = None, save_format: str = "xlsx"):
    def task(progress=None):
        started = perf_counter()
        save_elapsed = 0.0
        client = DbClient(conn_cfg, query_timeout)
        client.connect()
        try:
            on_done = None
            if save_dir:
                def _save_one(item: dict) -> None:
                    nonlocal save_elapsed
                    save_started = perf_counter()
                    try:
                        p = Path(save_dir)
                        p.mkdir(parents=True, exist_ok=True)
                        fn = exporter.safe_filename(item["name"])
                        if save_format == "csv":
                            exporter.save_csv(p / f"{fn}.csv", item["headers"], item["rows"])
                        else:
                            exporter.save_xlsx(
                                p / f"{fn}.xlsx",
                                [(item["name"], item["headers"], item["rows"])])
                    finally:
                        save_elapsed += perf_counter() - save_started
                on_done = _save_one

            result = run_time_query(client, registry, table_names, start, end, sn_filter,
                                    include_all, max_rows, date_epoch=date_epoch,
                                    progress=progress, on_table_done=on_done)
            result["elapsed_seconds"] = perf_counter() - started - save_elapsed
            return result
        finally:
            client.close()
    return task


def make_test_task(conn_cfg: dict):
    def task(progress=None):
        client = DbClient(conn_cfg, 30)
        return client.test()
    return task


def make_multi_code_task(conn_cfg: dict, query_timeout: int, codes: list[str],
                         selected_categories: list[str],
                         forced_type: str | None,
                         include_input_code: bool = True):
    def task(progress=None):
        started = perf_counter()
        client = DbClient(conn_cfg, query_timeout)
        client.connect()
        try:
            result = run_multi_code(client, codes, selected_categories,
                                    forced_type=forced_type,
                                    include_input_code=include_input_code,
                                    progress=progress)
            result["elapsed_seconds"] = perf_counter() - started
            return result
        finally:
            client.close()
    return task


def make_custom_query_task(conn_cfg: dict, query_timeout: int, table: str,
                           lookup_field: str, output_fields: list[str],
                           codes: list[str], keep_latest: bool,
                           cancel_event=None, date_epoch: str = "1900-01-01"):
    def task(progress=None):
        check_cancelled(cancel_event)
        started = perf_counter()
        client = DbClient(conn_cfg, query_timeout)
        client.connect()
        try:
            result = run_custom_query(client, table, lookup_field, output_fields,
                                      codes, keep_latest, progress=progress,
                                      cancel_event=cancel_event, date_epoch=date_epoch)
            result["elapsed_seconds"] = perf_counter() - started
            result["input_count"] = len(codes)
            return result
        finally:
            client.close()
    return task


def make_import_task(path: str, sn_aliases: dict):
    """在后台线程读取导入文件，返回 (headers, rows)，避免阻塞界面。"""
    def task(progress=None):
        return read_table_file(path, sn_aliases)
    return task


def make_export_task(jobs: list[tuple[Path, ExportSheets]], fmt: str):
    def task(progress=None):
        for path, sheets in jobs:
            if fmt == "csv":
                _, headers, rows = sheets[0]
                exporter.save_csv(path, headers, rows)
            else:
                exporter.save_xlsx(path, sheets)
    return task


def make_multi_table_task(conn_cfg: dict, query_timeout: int, registry,
                          table_names: list[str], codes: list[str],
                          include_all: bool, keep_latest: bool,
                          date_epoch: str = "1900-01-01"):
    def task(progress=None):
        started = perf_counter()
        client = DbClient(conn_cfg, query_timeout)
        client.connect()
        try:
            result = run_multi_table_query(client, registry, table_names, codes,
                                           include_all, keep_latest, progress=progress,
                                           date_epoch=date_epoch)
            result["elapsed_seconds"] = perf_counter() - started
            return result
        finally:
            client.close()
    return task
