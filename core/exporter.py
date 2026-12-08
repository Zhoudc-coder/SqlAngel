# -*- coding: utf-8 -*-
"""导出结果到 Excel(xlsx) 或 CSV。

- xlsx 使用 XlsxWriter（流式写入，速度快），支持多 Sheet、冻结首行、筛选。
- csv 使用 utf-8-sig 编码，Excel 双击打开中文不乱码。
"""
from __future__ import annotations

import csv
import datetime as _dt
import decimal
from pathlib import Path
from typing import Any


def _norm(v: Any) -> Any:
    """把数据库值规整为导出友好的类型。"""
    if v is None:
        return ""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (_dt.datetime, _dt.date, _dt.time)):
        return v
    if isinstance(v, bytes):
        return v.decode("utf-8", errors="replace")
    return str(v)


def _csv_value(v: Any) -> str:
    n = _norm(v)
    if isinstance(n, (_dt.datetime, _dt.date, _dt.time)):
        return n.isoformat(sep=" ") if isinstance(n, _dt.datetime) else n.isoformat()
    return "" if n == "" else str(n)


def sanitize_sheet_name(name: str) -> str:
    for ch in "\\/?*[]:":
        name = name.replace(ch, "_")
    name = name[:31].strip()
    return name or "Sheet"


def safe_filename(name: str) -> str:
    """把表名等转成合法文件名（去除 Windows 非法字符，保留长度）。"""
    for ch in '\\/:*?"<>|':
        name = name.replace(ch, "_")
    return name.strip() or "table"


def save_xlsx(path: str | Path, sheets: list[tuple[str, list[str], list[list]]]) -> None:
    """sheets: [(sheet_name, headers, rows), ...]

    xlsx 美化：浅色表头（加粗 + 浅蓝灰底 + 细边框）+ 隔行浅色带，颜色柔和便于对照列。
    """
    import xlsxwriter  # noqa: PLC0415

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = xlsxwriter.Workbook(str(path), {"constant_memory": True})

    header_fmt = workbook.add_format({
        "bold": True,
        "bg_color": "#DDE6F3",      # 浅蓝灰表头底（不刺眼）
        "border": 1,
        "border_color": "#C9D3E5",
        "align": "left",
        "valign": "vcenter",
    })
    band_fmt = workbook.add_format({"bg_color": "#F4F7FC"})  # 隔行浅色带

    used: set[str] = set()

    for sheet_name, headers, rows in sheets:
        base = sanitize_sheet_name(sheet_name)
        name = base
        k = 2
        while name in used:
            name = f"{base[:28]}({k})"
            k += 1
        used.add(name)

        ws = workbook.add_worksheet(name)
        ncols = max(1, len(headers))
        ws.set_column(0, ncols - 1, 16)
        if headers:
            ws.freeze_panes(1, 0)
            ws.autofilter(0, 0, max(1, len(rows)), ncols - 1)
            ws.write_row(0, 0, headers, header_fmt)
        for i, row in enumerate(rows, start=1):
            values = [_norm(v) for v in row]
            if i % 2 == 0:
                ws.write_row(i, 0, values, band_fmt)
            else:
                ws.write_row(i, 0, values)

    workbook.close()


def save_csv(path: str | Path, headers: list[str], rows: list[list]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([_csv_value(v) for v in row])
