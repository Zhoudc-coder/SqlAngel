# -*- coding: utf-8 -*-
"""导入文件并自动识别用于分Bin查询的 SN 列。"""
from __future__ import annotations

import csv
from pathlib import Path

from .multi_code import CATEGORY_ALIASES, detect_code_type_by_value

# 默认别名（config.json 里 app.sn_aliases 可覆盖/扩展）
DEFAULT_SN_ALIASES = {
    "Bracket_SN": ["Bracket_SN", "bracket sn", "Bracket SN", "Bracket", "bracket",
                   "支架SN", "支架序列号"],
    "CS_SN": ["CS_SN", "cs sn", "CS SN", "CS中支撑_Sn", "CS_Sn", "CS", "cs", "CS序列号"],
}


def detect_sn_column(headers, sn_aliases=None) -> tuple[int, str, str] | None:
    """识别 SN 列。

    返回 (列索引, 类型名, 实际表头) 或 None（未识别到）。
    匹配规则：大小写不敏感、去首尾空格；Bracket_SN 优先，CS_SN 其次。
    """
    aliases = sn_aliases if sn_aliases else DEFAULT_SN_ALIASES
    for kind in ("Bracket_SN", "CS_SN"):
        alias_set = {str(a).strip().lower()
                     for a in (aliases.get(kind) or []) if str(a).strip()}
        for i, h in enumerate(headers):
            if h is not None and str(h).strip().lower() in alias_set:
                return i, kind, str(h).strip()
    return None


def _detect_has_header(first_row, sn_aliases) -> bool:
    """判断首行是否为表头。

    规则：
      1) 任一单元格匹配内置或自定义码别名 → 表头；
      2) 第一个非空单元格符合任一码类特征 → 数据（无表头）；
      3) 其他情况 → 默认视为表头（保持原有行为）。
    """
    cells = [str(c).strip() if c is not None else "" for c in (first_row or [])]
    nonempty = [c for c in cells if c]

    alias_set = {
        str(alias).strip().lower()
        for alias_group in (CATEGORY_ALIASES, sn_aliases or {})
        for aliases in alias_group.values()
        for alias in aliases or []
    }
    if any(c.lower() in alias_set for c in nonempty):
        return True

    return not nonempty or detect_code_type_by_value(nonempty[0]) is None


def read_table_file(path, sn_aliases=None) -> tuple[list[str], list[list]]:
    """读取 xlsx / csv 文件，返回 (headers, rows)。

    自动判断首行是否为表头：若是表头则跳过首行；若首行本身是码（无表头），
    则保留首行，并生成占位表头（“列1”“列2”…），避免漏掉第一条数据。
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            all_rows = list(csv.reader(f))
    elif suffix in (".xlsx", ".xlsm"):
        import openpyxl  # noqa: PLC0415
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        try:
            all_rows = [list(r) for r in wb.active.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        raise ValueError("不支持的文件格式，请选择 .xlsx 或 .csv 文件")

    first_nonempty = next(
        (i for i, row in enumerate(all_rows)
         if any(cell is not None and str(cell).strip() for cell in row)),
        None,
    )
    if first_nonempty is None:
        raise ValueError("文件为空")

    first_row = all_rows[first_nonempty]
    has_header = _detect_has_header(first_row, sn_aliases)

    if has_header:
        headers = [str(h).strip() if h is not None else "" for h in first_row]
        rows = all_rows[first_nonempty + 1:]
    else:
        rows = all_rows[first_nonempty:]
        ncols = max(len(r) for r in rows)
        headers = [f"列{i + 1}" for i in range(ncols)]

    return headers, rows


def extract_sns(headers, rows, sn_aliases=None) -> tuple[list[str], str | None, bool]:
    """从文件中提取 SN 列表（去重、保留顺序、跳过空值）。

    返回 (sns, 识别到的列名或None, 是否回退到第一列)。
    """
    detected = detect_sn_column(headers, sn_aliases)
    if detected is None:
        idx, col_name, fallback = 0, None, True
    else:
        idx, _, col_name = detected
        fallback = False

    sns: list[str] = []
    seen: set[str] = set()
    for row in rows:
        if idx >= len(row):
            continue
        v = row[idx]
        if v is None or str(v).strip() == "":
            continue
        s = str(v).strip()
        if s not in seen:
            seen.add(s)
            sns.append(s)
    return sns, col_name, fallback
