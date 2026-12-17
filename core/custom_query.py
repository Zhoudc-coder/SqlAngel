# -*- coding: utf-8 -*-
"""自定义查询：用某张表的某个字段，查询该表其他一个或多个字段的数据。"""
from __future__ import annotations

from time import monotonic
from typing import Callable

from db.connection import DbClient, check_cancelled
from .convert import format_cell, test_time_sort_key

ProgressFn = Callable[[int, int, str], None]


def detect_input_column(headers, table_fields):
    """识别导入文件中用于查找的列。

    返回 (列索引, 匹配到的表字段名或None)。匹配规则：文件标题与表字段名大小写不敏感。
    """
    field_map = {str(f).strip().lower(): f for f in table_fields}
    for i, h in enumerate(headers):
        hh = str(h).strip().lower() if h is not None else ""
        if hh in field_map:
            return i, field_map[hh]
    return 0, None


def find_column_by_header(headers, field_name):
    """查找标题等于 field_name 的列索引，找不到返回 None（大小写不敏感、去首尾空格）。"""
    target = str(field_name).strip().lower()
    for i, h in enumerate(headers):
        if h is not None and str(h).strip().lower() == target:
            return i
    return None


# 每批 IN 的码数量（SQL Server 参数上限 2100，留余量）
BATCH_SIZE = 1000


def detect_indexed_fields(client: DbClient, table: str) -> set[str]:
    """返回该表有效、无筛选条件的索引首键字段（读系统目录）。

    查询 sys.indexes / sys.index_columns / sys.columns；失败时返回空集
    （视为无索引，走“整表加载”路径，结果依然正确）。
    """
    try:
        sql = (
            "SELECT c.name FROM sys.indexes i "
            "JOIN sys.index_columns ic ON i.object_id = ic.object_id "
            "AND i.index_id = ic.index_id "
            "JOIN sys.columns c ON ic.object_id = c.object_id "
            "AND ic.column_id = c.column_id "
            "WHERE i.object_id = OBJECT_ID(?) AND ic.key_ordinal = 1 "
            "AND i.is_disabled = 0 AND i.is_hypothetical = 0 AND i.has_filter = 0"
        )
        rows = client.execute(sql, [f"dbo.{table}"])
        return {str(r.get("name", "")) for r in rows}
    except Exception:
        return set()


def _add_to_index(index: dict[str, list[dict]], rows: list[dict],
                  lookup_field: str, cancel_event=None) -> None:
    for i, r in enumerate(rows):
        if i % BATCH_SIZE == 0:
            check_cancelled(cancel_event)
        value = r.get(lookup_field)
        key = "" if value is None else str(value).strip()
        if key:
            index.setdefault(key, []).append(r)


def run_custom_query(client: DbClient, table: str, lookup_field: str,
                     output_fields: list[str], codes: list[str],
                     keep_latest: bool = True,
                     progress: ProgressFn | None = None,
                     cancel_event=None,
                     date_epoch: str = "1900-01-01") -> dict:
    """执行自定义查询。

    性能策略：
      - 查找字段「有索引」：分批 IN 批量查询（利用索引，快）；
      - 查找字段「无索引」：一次把相关列整表读进内存（64GB 内存足够），构建内存索引，
        之后所有码都是内存查找 —— 全表扫描从“每码一次”变成“总共一次”。

    keep_latest=True ：每个输入码取最新一条（按 TestTime 最新）。
    keep_latest=False：返回全部匹配行（一个码可能展开成多行）。
    cancel_event：可选 threading.Event，置位时中止查询（抛 CancelledError）。
    date_epoch：日期字段（TestTime/StartTime/EndTime）格式化用的基准日。

    返回 {"headers", "rows", "errors"}；headers = [lookup_field] + output_fields。
    """
    headers = [lookup_field] + list(output_fields)

    # 需要查询的列：映射字段 + 输出字段（去重时额外加 TestTime）
    load_fields = [lookup_field] + list(output_fields)
    if keep_latest:
        load_fields.append("TestTime")
    load_fields = list(dict.fromkeys(load_fields))

    check_cancelled(cancel_event)
    indexed = detect_indexed_fields(client, table)
    check_cancelled(cancel_event)
    index: dict[str, list[dict]] = {}

    if lookup_field in indexed:
        # 有索引：分批 IN（快）
        lookup_codes = [code for code in dict.fromkeys((raw or "").strip() for raw in codes)
                        if code]
        total = len(lookup_codes)
        for i in range(0, total, BATCH_SIZE):
            check_cancelled(cancel_event)
            chunk = lookup_codes[i:i + BATCH_SIZE]
            found = client.fetch_by_field_in(table, lookup_field, chunk, load_fields,
                                             cancel_event=cancel_event)
            _add_to_index(index, found, lookup_field, cancel_event)
            if progress:
                progress(min(i + BATCH_SIZE, total), total,
                         f"批量查询 {min(i + BATCH_SIZE, total)}/{total}")
    else:
        # 无索引：一次整表加载相关列，构建内存索引
        total_rows = 0
        if hasattr(client, "count_rows_estimate"):
            total_rows = client.count_rows_estimate(table)
        if progress:
            if total_rows > 0:
                progress(0, total_rows, f"查找字段无索引，正在加载 {table}")
            else:
                progress(-1, -1, f"查找字段无索引，正在加载 {table} 相关列…")
        last_read_report = monotonic()

        def on_rows(n: int) -> None:
            nonlocal last_read_report
            if progress is None:
                return
            if 0 < total_rows and n <= total_rows:
                progress(n, total_rows, f"加载 {table}")
            else:
                now = monotonic()
                if now - last_read_report >= 1.0:
                    last_read_report = now
                    progress(-1, -1, f"加载 {table}，已读取 {n:,} 行")

        all_rows = client.fetch_all_columns(table, load_fields, on_rows=on_rows,
                                            cancel_event=cancel_event)
        if progress:
            progress(-1, -1, f"{table} 已读取 {len(all_rows):,} 行，正在构建内存索引…")
        _add_to_index(index, all_rows, lookup_field, cancel_event)

    # 逐码输出（内存匹配，速度快；日期字段统一转成字符串，避免导出成 4XXXX.xxx）
    rows: list[list] = []
    for raw in codes:
        check_cancelled(cancel_event)
        code = (raw or "").strip()
        if not code:
            continue
        matches = index.get(code, [])
        if not matches:
            rows.append([code] + [""] * len(output_fields))
            continue
        if keep_latest:
            latest = max(matches, key=test_time_sort_key)
            rows.append([code] + [format_cell(f, latest.get(f, ""), date_epoch)
                                  for f in output_fields])
        else:
            for r in matches:
                rows.append([code] + [format_cell(f, r.get(f, ""), date_epoch)
                                      for f in output_fields])

    check_cancelled(cancel_event)
    return {"headers": headers, "rows": rows, "errors": []}
