# -*- coding: utf-8 -*-
"""分Bin信息查询：输入 D码(Bracket_SN) 或 7码(CS_SN)，级联查出 8 张表的字段。

流程：
  1) 识别输入码类型（末尾 D=“D结尾9位码”、末尾 7=“7结尾9位码”）。
  2) 用该码在 Table_Bracket绑码 中反查出另一个码（SN <-> CS中支撑_Sn）。
  3) 按 bin_mapping.json 的 steps 顺序分批查表（取 TestTime 最新一条）。
  4) M码表（Table_CA模组绑码）用 CA_CS绑码 查出的 SNB/SNC 分别再查一次。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Callable

from db.connection import DbClient, read_latest_rows
from .convert import make_row_formatter
from .query_stats import BatchTimings
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]

BIN_BATCH_SIZE = 10_000


def detect_code_type(code: str) -> str | None:
    """返回 'D' / '7' / 'M' / None（无法识别）。"""
    c = (code or "").strip()
    if not c:
        return None
    last = c[-1].upper()
    if last in ("D", "7", "M"):
        return last
    return None


@dataclass(slots=True)
class _BinRow:
    code: str
    values: list[Any]
    bracket: str = ""
    cs: str = ""
    m_codes: dict[str, str] = field(default_factory=dict)
    error: str = ""

    def step_key(self, step: dict) -> str:
        if step["key_type"] == "D":
            return self.bracket
        if step["key_type"] == "7":
            return self.cs
        return self.m_codes.get(step.get("key_source", ""), "")


def run_bin_query(client: DbClient, registry: Registry, codes: list[str],
                  include_query_code: bool = True,
                  date_epoch: str = "1900-01-01",
                  progress: ProgressFn | None = None) -> dict:
    """分批递进查表，逐批释放数据库原始记录，并保持输入顺序及输出列布局。"""
    mapping = registry.bin_mapping
    resolve = mapping["resolve"]
    steps = []
    for step in mapping["steps"]:
        fields = [o["db"] for o in step["outputs"]]
        steps.append((step, list(dict.fromkeys(fields)), make_row_formatter(fields, date_epoch)))
    headers = registry.bin_headers(include_query_code)
    rows: list[list[Any]] = []
    errors: list[dict] = []
    timings = BatchTimings()
    processing_seconds = 0.0
    total = len(codes)
    last_report = 0.0

    for start in range(0, total, BIN_BATCH_SIZE):
        raw_batch = codes[start:start + BIN_BATCH_SIZE]
        end = start + len(raw_batch)
        batch_started = perf_counter()
        db_seconds = 0.0
        rows_read = 0
        slow_step = ""
        slow_seconds = 0.0

        def read(table: str, db_field: str, keys, columns: list[str]) -> tuple[dict, dict]:
            nonlocal db_seconds, rows_read, slow_step, slow_seconds, last_report
            now = perf_counter()
            if progress and now - last_report >= 0.5:
                progress(start, total, f"查询 {table} · 本批第 {start + 1:,}–{end:,} 条")
                last_report = now
            lookup_started = perf_counter()
            hits, failures = read_latest_rows(client, table, db_field, keys, columns)
            seconds = perf_counter() - lookup_started
            db_seconds += seconds
            rows_read += len(hits)
            if seconds > slow_seconds:
                slow_seconds = seconds
                slow_step = f"最耗时步骤 {table}.{db_field} {seconds:.3f} 秒"
            return hits, failures

        batch = []
        groups: dict[str, list[_BinRow]] = {"D": [], "7": []}
        for raw in raw_batch:
            code = raw.strip()
            item = _BinRow(code, [code] if include_query_code else [])
            code_type = detect_code_type(code)
            if not code:
                item.error = "空码，跳过。"
            elif code_type not in groups:
                item.error = f"无法识别的码类型（{code}）。分Bin查询只接受 D结尾9位码 或 7结尾9位码。"
            else:
                groups[code_type].append(item)
            batch.append(item)

        table = resolve["table"]
        for code_type, items in groups.items():
            if not items:
                continue
            spec = resolve[code_type]
            search_field, other_field = spec["sn_field"], spec["cs_field"]
            hits, failures = read(table, search_field, (item.code for item in items),
                                  [search_field, other_field])
            bracket_field, cs_field = ((search_field, other_field) if code_type == "D"
                                       else (other_field, search_field))
            for item in items:
                row = hits.get(item.code)
                if item.code in failures:
                    item.error = failures[item.code]
                elif row is None:
                    item.error = f"在 {table} 中未找到该码（{item.code}）对应的绑码记录。"
                else:
                    item.bracket = str(row.get(bracket_field) or "")
                    item.cs = str(row.get(cs_field) or "")

        for step, fields, format_row in steps:
            table = step["table"]
            outputs = step["outputs"]
            keys = [(item, item.step_key(step)) for item in batch if not item.error]
            required = {key: None for _, key in keys if key}
            hits, failures = ({}, {})
            if required:
                hits, failures = read(table, step["sn_field"], required, fields)
            for item, key in keys:
                if key in failures:
                    item.error = failures[key]
                    continue
                row = hits.get(key)
                if row is None:
                    item.values.extend([""] * len(outputs))
                    continue
                values = format_row(row)
                item.values.extend(values)
                if table == "Table_CA_CS绑码":
                    for output, value in zip(outputs, values):
                        if output["name"] in ("SNB", "SNC"):
                            item.m_codes[output["name"]] = str(value or "")

        for item in batch:
            if item.error:
                errors.append({"code": item.code, "error": item.error})
                item.values.extend([""] * (len(headers) - len(item.values)))
            rows.append(item.values)

        timings.add(len(batch), rows_read, db_seconds, slow_step)
        processing_seconds += perf_counter() - batch_started - db_seconds
        if progress:
            progress(end, total, "已完成分Bin查询")
            last_report = perf_counter()

    return {"headers": headers, "rows": rows, "errors": errors,
            "diagnostics": [timings.summary("分Bin输入批次", processing_seconds)]}
