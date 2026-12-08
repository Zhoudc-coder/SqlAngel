# -*- coding: utf-8 -*-
"""导入文件并自动识别用于分Bin查询的 SN 列。"""
from __future__ import annotations

import csv
from pathlib import Path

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


def read_table_file(path) -> tuple[list[str], list[list]]:
    """读取 xlsx / csv 文件，返回 (headers, rows)。"""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            all_rows = list(csv.reader(f))
    elif suffix in (".xlsx", ".xlsm"):
        import openpyxl  # noqa: PLC0415
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb.active
        all_rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        raise ValueError("不支持的文件格式，请选择 .xlsx 或 .csv 文件")

    if not all_rows:
        raise ValueError("文件为空")

    headers = [str(h).strip() if h is not None else "" for h in all_rows[0]]
    rows = all_rows[1:]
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
