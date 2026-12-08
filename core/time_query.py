# -*- coding: utf-8 -*-
"""时间范围查询：按 TestTime 区间一次查询多张表。"""
from __future__ import annotations

from typing import Any, Callable

from db.connection import DbClient, DbError
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]


def run_time_query(client: DbClient, registry: Registry, table_names: list[str],
                   start, end, sn_filter: str | None,
                   include_all: bool = False, max_rows: int = 200000,
                   progress: ProgressFn | None = None) -> dict:
    """执行时间范围查询。

    返回：
      {
        "tables": [ {"name", "headers", "rows", "truncated"} , ... ],
        "errors": [ {"table", "error"}, ... ]
      }
    """
    results: list[dict[str, Any]] = []
    errors: list[dict] = []
    total = len(table_names)

    for idx, name in enumerate(table_names):
        if progress:
            progress(idx + 1, total, f"查询 {name}")
        table = registry.get_table(name)
        if table is None:
            errors.append({"table": name, "error": "未知表名"})
            continue
        fields = registry.useful_fields(table, include_all)
        try:
            rows = client.fetch_by_time(name, fields, start, end, sn_filter, max_rows + 1)
            truncated = len(rows) > max_rows
            if truncated:
                rows = rows[:max_rows]
            results.append({
                "name": name,
                "headers": fields,
                "rows": [[r.get(f, "") for f in fields] for r in rows],
                "truncated": truncated,
            })
        except DbError as exc:
            errors.append({"table": name, "error": str(exc)})

    return {"tables": results, "errors": errors}
