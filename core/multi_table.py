# -*- coding: utf-8 -*-
"""多表查找：把用户输入的码作为查找键，在勾选的多张表中按主键“SN”批量查询。

说明：
  - 统一匹配每张表的主键字段“SN”。
  - 每张表的结果：首列是输入码（标题为“SN”），后面跟该表要导出的字段，
    且行顺序与输入码顺序一致；查不到的码输出一行空值，便于定位未命中的码。
  - “有重复数据时只保留最新一条”按 TestTime 最新一条处理。
"""
from __future__ import annotations

from time import monotonic
from typing import Callable

from db.connection import DbClient
from .convert import format_cell, test_time_sort_key
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]

BATCH_SIZE = 1000
PROGRESS_INTERVAL = 0.5
MATCH_FIELD = "SN"


def run_multi_table_query(client: DbClient, registry: Registry,
                          table_names: list[str], codes: list[str],
                          include_all: bool = False,
                          keep_latest: bool = False,
                          progress: ProgressFn | None = None,
                          date_epoch: str = "1900-01-01") -> dict:
    """执行多表查找。

    date_epoch：日期字段（TestTime/StartTime/EndTime）格式化用的基准日。
    progress：查询阶段统计当前表已查的不同 SN 数，整理阶段统计已处理的原始输入条数。

    返回：
      {
        "tables": [{"name", "headers", "rows"}, ...],
        "codes": [...],
        "match_field": "SN",
        "queried_count": int,       # 按表累计实际查询的不同 SN 数
      }
    """
    match_field = MATCH_FIELD

    # 只去掉 SQL 参数中的重复码，输出仍按原始输入顺序逐条展开。
    lookup_codes = [code for code in dict.fromkeys((raw or "").strip() for raw in codes)
                    if code]
    lookup_total = len(lookup_codes)
    input_total = len(codes)
    tables_out: list[dict] = []
    total_tables = len(table_names)
    last_report = 0.0

    def report(current: int, total: int, message: str, *, force: bool = False) -> None:
        nonlocal last_report
        if progress is None:
            return
        now = monotonic()
        if force or now - last_report >= PROGRESS_INTERVAL:
            last_report = now
            progress(current, total, message)

    for ti, table_name in enumerate(table_names):
        table_label = f"第 {ti + 1}/{total_tables} 张表 {table_name}"
        table = registry.get_table(table_name)
        if table is None:
            report(0, 0, f"{table_label} 未知表名", force=True)
            continue

        querying = f"{table_label} · 已查不同 SN"
        report(0, lookup_total, querying, force=True)

        # 输出字段：有用字段或全部字段（均不含 TestData/JsonData）
        base_fields = registry.useful_fields(table, include_all)
        # 匹配字段放最前，避免重复
        output_fields = [match_field] + [f for f in base_fields if f != match_field]

        load_fields = list(output_fields)
        if keep_latest:
            load_fields.append("TestTime")
        load_fields = list(dict.fromkeys(load_fields))

        # 分批 IN 查询，构建 {码: [行...]} 内存索引
        index: dict[str, list[dict]] = {}
        for i in range(0, lookup_total, BATCH_SIZE):
            chunk = lookup_codes[i:i + BATCH_SIZE]
            found = client.fetch_by_field_in(table_name, match_field, chunk, load_fields)
            for r in found:
                value = r.get(match_field)
                key = "" if value is None else str(value).strip()
                if key:
                    index.setdefault(key, []).append(r)
            checked = i + len(chunk)
            report(checked, lookup_total, querying, force=checked == lookup_total)

        # 逐码输出，保留输入顺序；未命中输出空行；日期字段统一转字符串
        rows: list[list] = []
        other_fields = output_fields[1:]
        preparing = f"{table_label} · 已整理输入"
        report(0, input_total, preparing, force=True)
        for start in range(0, input_total, BATCH_SIZE):
            end = min(start + BATCH_SIZE, input_total)
            for raw in codes[start:end]:
                code = (raw or "").strip()
                if not code:
                    continue
                matches = index.get(code, [])
                if not matches:
                    rows.append([code] + [""] * len(other_fields))
                elif keep_latest:
                    latest = max(matches, key=test_time_sort_key)
                    rows.append([code] + [format_cell(f, latest.get(f, ""), date_epoch)
                                          for f in other_fields])
                else:
                    for r in matches:
                        rows.append([code] + [format_cell(f, r.get(f, ""), date_epoch)
                                              for f in other_fields])
            if end < input_total:
                report(end, input_total, preparing)

        tables_out.append({"name": table_name, "headers": output_fields, "rows": rows})
        report(input_total, input_total, f"{table_label} · 输出 {len(rows):,} 行", force=True)

    return {
        "tables": tables_out,
        "codes": codes,
        "match_field": match_field,
        "queried_count": lookup_total * len(tables_out),
    }
