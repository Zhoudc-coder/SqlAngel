# -*- coding: utf-8 -*-
"""导出结果到 Excel(xlsx) 或 CSV。

- xlsx 使用 XlsxWriter（流式写入，速度快），支持多 Sheet、冻结首行、筛选。
- csv 使用 utf-8-sig 编码，Excel 双击打开中文不乱码。
"""
from __future__ import annotations

import csv
import datetime as _dt
import decimal
from contextlib import contextmanager
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

XLSX_MAX_DATA_ROWS = 1_048_575  # 每个工作表预留一行表头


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
    name = name[:31].strip().strip("'").strip()
    if name.casefold() == "history":
        return "History_"
    return name or "Sheet"


def _claim_sheet_name(base: str, used: set[str], part: int = 1) -> str:
    while True:
        suffix = "" if part == 1 else f"({part})"
        name = base[:31 - len(suffix)] + suffix
        if name.casefold() not in used:
            used.add(name.casefold())
            return name
        part += 1


def safe_filename(name: str) -> str:
    """把表名等转成合法文件名（去除 Windows 非法字符，保留长度）。"""
    for ch in '\\/:*?"<>|':
        name = name.replace(ch, "_")
    return name.strip() or "table"


@contextmanager
def _export_target(path: Path):
    """写完后再替换目标文件，避免失败时留下不完整文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".export-", dir=path.parent) as directory:
        temp_path = Path(directory) / path.name
        yield temp_path
        temp_path.replace(path)


def save_xlsx(path: str | Path, sheets: list[tuple[str, list[str], list[list]]]) -> None:
    """sheets: [(sheet_name, headers, rows), ...]

    导出美化：
      - 表头：端正字体（微软雅黑）加粗、粗细适中，柔和蓝色底 + 细边框；
      - 数据区：隔行淡暖色（浅米黄），便于横向对照，不刺眼；
      - 冻结首行 + 自动筛选，列宽统一。
      - 超出单个工作表容量时按原顺序续写，每个工作表重复表头。
    """
    import xlsxwriter  # noqa: PLC0415

    options = {
        "constant_memory": True,
        "strings_to_formulas": False,
        "strings_to_urls": False,
    }
    with _export_target(Path(path)) as target:
        with xlsxwriter.Workbook(str(target), options) as workbook:
            _write_sheets(workbook, sheets)


def _write_sheets(workbook, sheets: list[tuple[str, list[str], list[list]]]) -> None:
    header_fmt = workbook.add_format({
        "font_name": "Microsoft YaHei",
        "font_size": 11,
        "bold": True,
        "font_color": "#1F3556",
        "bg_color": "#DCE7F5",       # 柔和蓝底
        "border": 1,
        "border_color": "#B9CDE8",
        "align": "left",
        "valign": "vcenter",
    })
    # 普通数据行（仅统一字体/颜色，不填底色）
    body_fmt = workbook.add_format({
        "font_name": "Microsoft YaHei",
        "font_size": 10.5,
        "font_color": "#2B3852",
        "valign": "vcenter",
    })
    # 隔行淡暖色（浅米黄）
    band_fmt = workbook.add_format({
        "font_name": "Microsoft YaHei",
        "font_size": 10.5,
        "font_color": "#2B3852",
        "bg_color": "#FDF6E7",
        "valign": "vcenter",
    })

    used: set[str] = set()
    first_names = [_claim_sheet_name(sanitize_sheet_name(name), used)
                   for name, _, _ in sheets]
    for first_name, (_, headers, rows) in zip(first_names, sheets):
        row_iter = iter(rows)
        ncols = max(1, len(headers))
        offsets = range(0, max(1, len(rows)), XLSX_MAX_DATA_ROWS)
        for part, offset in enumerate(offsets, start=1):
            name = first_name if part == 1 else _claim_sheet_name(first_name, used, part)
            ws = workbook.add_worksheet(name)
            ws.set_column(0, ncols - 1, 18)
            count = min(len(rows) - offset, XLSX_MAX_DATA_ROWS)
            if headers:
                ws.set_row(0, 22)
                ws.freeze_panes(1, 0)
                ws.autofilter(0, 0, max(1, count), ncols - 1)
                if ws.write_row(0, 0, headers, header_fmt) != 0:
                    raise ValueError(f"工作表 {name} 的表头超出 Excel 限制。")
            for i, row in enumerate(islice(row_iter, count), start=1):
                fmt = band_fmt if i % 2 == 0 else body_fmt
                if ws.write_row(i, 0, [_norm(v) for v in row], fmt) != 0:
                    raise ValueError(
                        f"工作表 {name} 的第 {i + 1} 行超出 Excel 限制，请改用 CSV 导出。")


def save_csv(path: str | Path, headers: list[str], rows: list[list]) -> None:
    with _export_target(Path(path)) as target, target.open(
            "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([_csv_value(v) for v in row])
