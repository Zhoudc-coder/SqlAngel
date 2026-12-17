# -*- coding: utf-8 -*-
"""多表查找：把用户输入的码作为查找键，在勾选的多张表中按主键“SN”批量查询。

说明：
  - 统一匹配每张表的主键字段“SN”。
  - 每张表的结果：首列是输入码（标题为“SN”），后面跟该表要导出的字段，
    且行顺序与输入码顺序一致；查不到的码输出一行空值，便于定位未命中的码。
  - “有重复数据时只保留最新一条”按 TestTime 最新一条处理。
"""
from __future__ import annotations

from collections import Counter
from time import monotonic, perf_counter
from typing import Callable

from db.connection import DbClient
from .convert import make_row_formatter, test_time_sort_key
from .query_stats import BatchTimings
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]

BATCH_SIZE = 1000
PROGRESS_INTERVAL = 0.5
MATCH_FIELD = "SN"


def _fetch_match_batches(client: DbClient, table: str, codes: list[str], fields: list[str]):
    batch_lookup = getattr(client, "iter_code_match_batches", None)
    if batch_lookup is not None:
        yield from batch_lookup(table, MATCH_FIELD, codes, fields, BATCH_SIZE)
        return
    for start in range(0, len(codes), BATCH_SIZE):
        batch = codes[start:start + BATCH_SIZE]
        started = perf_counter()
        rows = client.fetch_by_field_in(table, MATCH_FIELD, batch, fields)
        yield batch, rows, "参数批查", perf_counter() - started
        del rows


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
        "diagnostics": [...],
      }
    """
    match_field = MATCH_FIELD

    # 只去掉 SQL 参数中的重复码，输出仍按原始输入顺序逐条展开。
    normalized_codes = [(raw or "").strip() for raw in codes]
    occurrences = Counter(normalized_codes)
    occurrences.pop("", None)
    lookup_codes = list(occurrences)
    lookup_total = len(lookup_codes)
    input_total = len(codes)
    tables_out: list[dict] = []
    diagnostics: list[str] = []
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
        timings = BatchTimings()
        processing_seconds = 0.0

        # 输出字段：有用字段或全部字段（均不含 TestData/JsonData）
        base_fields = registry.useful_fields(table, include_all)
        # 匹配字段放最前，避免重复
        output_fields = [match_field] + [f for f in base_fields if f != match_field]

        load_fields = list(output_fields)
        if keep_latest:
            load_fields.append("TestTime")
        load_fields = list(dict.fromkeys(load_fields))

        # 每批只保留整理后的结果，原始记录在本批处理完后释放。
        by_code: dict[str, list[list]] = {}
        other_fields = output_fields[1:]
        format_row = make_row_formatter(other_fields, date_epoch)
        for chunk, found, mode, seconds in _fetch_match_batches(
            client, table_name, lookup_codes, load_fields
        ):
            processing_started = perf_counter()
            chunk_keys = set(chunk)
            index: dict[str, list[dict]] = {}
            for r in found:
                value = r.get(match_field)
                key = "" if value is None else str(value).strip()
                if key in chunk_keys:
                    index.setdefault(key, []).append(r)
            for key, matches in index.items():
                if keep_latest:
                    matches = [max(matches, key=test_time_sort_key)]
                by_code[key] = [[key, *format_row(row)] for row in matches]
            timings.add(len(chunk), len(found), seconds, mode)
            del index, found
            processing_seconds += perf_counter() - processing_started
            report(timings.keys, lookup_total, querying, force=timings.keys == lookup_total)

        # 按输入次序展开重复码和未命中行。
        rows: list[list] = []
        preparing = f"{table_label} · 已整理输入"
        report(0, input_total, preparing, force=True)
        blank = [""] * len(other_fields)
        assembly_started = perf_counter()
        for start in range(0, input_total, BATCH_SIZE):
            end = min(start + BATCH_SIZE, input_total)
            for code in normalized_codes[start:end]:
                if not code:
                    continue
                repeated = occurrences[code] > 1
                matches = by_code.get(code) if repeated else by_code.pop(code, None)
                if not matches:
                    rows.append([code, *blank])
                elif repeated:
                    rows.extend(row.copy() for row in matches)
                else:
                    rows.extend(matches)
            if end < input_total:
                report(end, input_total, preparing)

        tables_out.append({"name": table_name, "headers": output_fields, "rows": rows})
        processing_seconds += perf_counter() - assembly_started
        diagnostics.append(timings.summary(table_label, processing_seconds))
        report(input_total, input_total, f"{table_label} · 输出 {len(rows):,} 行", force=True)

    return {
        "tables": tables_out,
        "codes": codes,
        "match_field": match_field,
        "queried_count": lookup_total * len(tables_out),
        "diagnostics": diagnostics,
    }
