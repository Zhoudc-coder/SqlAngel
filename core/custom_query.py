# -*- coding: utf-8 -*-
"""自定义查询：用某张表的某个字段，查询该表其他一个或多个字段的数据。"""
from __future__ import annotations

from typing import Callable

from db.connection import DbClient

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


def run_custom_query(client: DbClient, table: str, lookup_field: str,
                     output_fields: list[str], codes: list[str],
                     keep_latest: bool = True,
                     progress: ProgressFn | None = None) -> dict:
    """执行自定义查询。

    优化：分批 IN 批量查询（而非逐条点查）。查找字段常无索引，逐条点查会每码一次全表扫描；
    改为分批 `WHERE 字段 IN (...)`，把大量扫描合并成少数几次，再在内存中按码匹配。

    keep_latest=True ：每个输入码取最新一条（按 TestTime 最新）。
    keep_latest=False：返回全部匹配行（一个码可能展开成多行）。

    返回 {"headers", "rows", "errors"}；headers = [lookup_field] + output_fields。
    """
    headers = [lookup_field] + list(output_fields)

    # 需要查询的列：映射字段 + 输出字段（去重时额外加 TestTime）
    load_fields = [lookup_field] + list(output_fields)
    if keep_latest:
        load_fields.append("TestTime")
    load_fields = list(dict.fromkeys(load_fields))

    # 分批 IN 查询，收集所有匹配行，构建 {码: [行, ...]} 索引
    index: dict[str, list[dict]] = {}
    total = len(codes)
    for i in range(0, total, BATCH_SIZE):
        chunk = codes[i:i + BATCH_SIZE]
        found = client.fetch_by_field_in(table, lookup_field, chunk, load_fields)
        for r in found:
            key = str(r.get(lookup_field, "")).strip()
            if key:
                index.setdefault(key, []).append(r)
        if progress:
            progress(min(i + BATCH_SIZE, total), total,
                     f"批量查询 {min(i + BATCH_SIZE, total)}/{total}")

    # 逐码输出（内存匹配，速度快，不再逐码上报进度）
    rows: list[list] = []
    for raw in codes:
        code = (raw or "").strip()
        if not code:
            continue
        matches = index.get(code, [])
        if not matches:
            rows.append([code] + [""] * len(output_fields))
            continue
        if keep_latest:
            latest = max(matches, key=lambda r: r.get("TestTime") or "")
            rows.append([code] + [latest.get(f, "") for f in output_fields])
        else:
            for r in matches:
                rows.append([code] + [r.get(f, "") for f in output_fields])

    return {"headers": headers, "rows": rows, "errors": []}
