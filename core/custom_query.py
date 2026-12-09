# -*- coding: utf-8 -*-
"""自定义查询：用某张表的某个字段，查询该表其他一个或多个字段的数据。"""
from __future__ import annotations

from typing import Callable

from db.connection import DbClient, DbError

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


def run_custom_query(client: DbClient, table: str, lookup_field: str,
                     output_fields: list[str], codes: list[str],
                     keep_latest: bool = True,
                     progress: ProgressFn | None = None) -> dict:
    """执行自定义查询。

    keep_latest=True ：每个输入码取最新一条（按 TestTime 最新）。
    keep_latest=False：返回全部匹配行（一个码可能展开成多行）。

    返回 {"headers", "rows", "errors"}；headers = [lookup_field] + output_fields（真实表字段名）。
    """
    headers = [lookup_field] + list(output_fields)
    rows: list[list] = []
    errors: list[dict] = []
    total = len(codes)

    for idx, raw in enumerate(codes):
        code = (raw or "").strip()
        if progress:
            progress(idx + 1, total, f"查询 {code}")
        if not code:
            continue
        try:
            if keep_latest:
                row = client.fetch_latest_by_sn(table, lookup_field, code, output_fields)
                found = [row] if row else []
            else:
                found = client.fetch_all_by_field(table, lookup_field, code, output_fields)

            if found:
                for r in found:
                    rows.append([code] + [r.get(f, "") for f in output_fields])
            else:
                rows.append([code] + [""] * len(output_fields))
        except DbError as exc:
            errors.append({"code": code, "error": str(exc)})
            rows.append([code] + [""] * len(output_fields))

    return {"headers": headers, "rows": rows, "errors": errors}
