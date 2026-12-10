# -*- coding: utf-8 -*-
"""时间范围查询：按 TestTime 区间一次查询多张表。"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Callable

from db.connection import DbClient, DbError
from .convert import format_cell
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]


def drop_empty_columns(headers: list[str], rows: list[list]):
    """剔除整列全为空（None/空串）的字段，返回 (headers, rows, dropped)。"""
    if not rows:
        return headers, rows, []
    keep = []
    dropped = []
    for i, h in enumerate(headers):
        if any(r[i] not in (None, "") for r in rows):
            keep.append(i)
        else:
            dropped.append(h)
    new_headers = [headers[i] for i in keep]
    new_rows = [[r[i] for i in keep] for r in rows]
    return new_headers, new_rows, dropped


def run_time_query(client: DbClient, registry: Registry, table_names: list[str],
                   start, end, sn_filter: str | None,
                   include_all: bool = False, max_rows: int = 0,
                   date_epoch: str = "1900-01-01",
                   progress: ProgressFn | None = None) -> dict:
    """执行时间范围查询。

    start/end 为 Python datetime，直接作为 datetime 参数与库内 TestTime(datetime) 比较，
    无隐式类型转换，边界精确。

    progress 约定：
      progress(-1, -1, msg) 表示“不定总量”的行数进度（msg 带“已查询 N 行”）。

    返回：
      {
        "tables": [ {"name", "headers", "rows", "truncated", "dropped"} , ... ],
        "errors": [ {"table", "error"}, ... ]
      }
    """
    results: list[dict[str, Any]] = []
    errors: list[dict] = []
    total = len(table_names)

    for idx, name in enumerate(table_names):
        if progress:
            progress(-1, -1, f"正在查询 {name}（第 {idx + 1}/{total} 张表）…")
        table = registry.get_table(name)
        if table is None:
            errors.append({"table": name, "error": "未知表名"})
            continue
        fields = registry.useful_fields(table, include_all)
        try:
            def on_rows(n: int) -> None:
                if progress:
                    progress(-1, -1, f"{name}：已查询 {n} 行")

            if max_rows and max_rows > 0:
                raw = client.fetch_by_time(name, fields, start, end, sn_filter,
                                           max_rows + 1, on_rows=on_rows)
                truncated = len(raw) > max_rows
                if truncated:
                    raw = raw[:max_rows]
            else:
                raw = client.fetch_by_time(name, fields, start, end, sn_filter,
                                           0, on_rows=on_rows)
                truncated = False

            rows = [[format_cell(f, r.get(f, ""), date_epoch) for f in fields]
                    for r in raw]
            headers = list(fields)
            dropped: list[str] = []
            # “有用字段”模式：剔除整列全空的废弃字段（如 最大值/对应角度 等）
            if not include_all:
                headers, rows, dropped = drop_empty_columns(headers, rows)

            results.append({
                "name": name,
                "headers": headers,
                "rows": rows,
                "truncated": truncated,
                "dropped": dropped,
            })
            if progress:
                progress(-1, -1, f"{name} 完成，共 {len(rows)} 行")
        except DbError as exc:
            errors.append({"table": name, "error": str(exc)})

    return {"tables": results, "errors": errors}
