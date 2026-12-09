# -*- coding: utf-8 -*-
"""多码转换：在 Bracket_SN / CS_SN / 48位SN 三类码之间互相转换。

涉及两张表：
  - Table_Bracket绑码：SN=Bracket_SN，CS中支撑_Sn=CS_SN
  - Table_搓动码绑码：SN=Bracket_SN，明码=48位SN

注意：“明码”是中文字段名，查询时一律用 quote_ident() 包成 [明码]，
并保持 SQL 字符串为 Unicode，避免中文乱码。
"""
from __future__ import annotations

from typing import Callable

from db.connection import DbClient, DbError

ProgressFn = Callable[[int, int, str], None]

BRACKET_TABLE = "Table_Bracket绑码"
CUODONG_TABLE = "Table_搓动码绑码"

# 码类型识别顺序（先 Bracket_SN，再 CS_SN，最后 48位SN）
CODE_ORDER = ("Bracket_SN", "CS_SN", "SN48")


def detect_code_type_by_value(code: str) -> str | None:
    """根据码的特征（长度/结尾字符）判断码类型。"""
    c = (code or "").strip()
    n = len(c)
    if n == 48:
        return "SN48"
    if n == 9:
        last = c[-1].upper()
        if last == "D":
            return "Bracket_SN"
        if last == "7":
            return "CS_SN"
    return None


def detect_code_type_by_header(headers, sn_aliases=None):
    """根据列标题（别名）判断码类型。返回 (列索引, 类型, 表头) 或 None。"""
    aliases = sn_aliases or {}
    for kind in CODE_ORDER:
        alias_set = {str(a).strip().lower()
                     for a in (aliases.get(kind) or []) if str(a).strip()}
        for i, h in enumerate(headers):
            if h is not None and str(h).strip().lower() in alias_set:
                return i, kind, str(h).strip()
    return None


def _convert_one(client: DbClient, code: str, code_type: str) -> tuple[str, str, str]:
    """由一类码查出另外两类，返回 (Bracket_SN, CS_SN, 48位SN)。"""
    bracket = cs = sn48 = ""
    if code_type == "Bracket_SN":
        bracket = code
        row = client.fetch_latest_by_sn(BRACKET_TABLE, "SN", code, ["CS中支撑_Sn"])
        if row:
            cs = str(row.get("CS中支撑_Sn") or "")
        row = client.fetch_latest_by_sn(CUODONG_TABLE, "SN", code, ["明码"])
        if row:
            sn48 = str(row.get("明码") or "")
    elif code_type == "CS_SN":
        cs = code
        row = client.fetch_latest_by_sn(BRACKET_TABLE, "CS中支撑_Sn", code, ["SN"])
        if row:
            bracket = str(row.get("SN") or "")
        if bracket:
            row = client.fetch_latest_by_sn(CUODONG_TABLE, "SN", bracket, ["明码"])
            if row:
                sn48 = str(row.get("明码") or "")
    elif code_type == "SN48":
        sn48 = code
        row = client.fetch_latest_by_sn(CUODONG_TABLE, "明码", code, ["SN"])
        if row:
            bracket = str(row.get("SN") or "")
        if bracket:
            row = client.fetch_latest_by_sn(BRACKET_TABLE, "SN", bracket, ["CS中支撑_Sn"])
            if row:
                cs = str(row.get("CS中支撑_Sn") or "")
    return bracket, cs, sn48


def run_multi_code(client: DbClient, codes: list[str],
                   forced_type: str | None = None,
                   progress: ProgressFn | None = None) -> dict:
    """执行多码转换。

    forced_type: 若由“列标题”识别出了码类型则传入（整列同类型）；为 None 时逐个码按特征识别。

    返回：
      {
        "headers": ["输入码", "Bracket_SN", "CS_SN", "48位SN"],
        "rows": [[...], ...],
        "errors": [ {code, error}, ... ]
      }
    """
    headers = ["输入码", "Bracket_SN", "CS_SN", "48位SN"]
    rows: list[list] = []
    errors: list[dict] = []
    total = len(codes)

    for idx, raw in enumerate(codes):
        code = (raw or "").strip()
        if progress:
            progress(idx + 1, total, f"转换 {code}")
        try:
            if not code:
                raise DbError("空码，跳过。")
            code_type = forced_type or detect_code_type_by_value(code)
            if code_type is None:
                raise DbError(f"无法识别的码类型（{code}）。")
            b, c, s = _convert_one(client, code, code_type)
            rows.append([code, b, c, s])
        except DbError as exc:
            errors.append({"code": code, "error": str(exc)})
            rows.append([code, "", "", ""])

    return {"headers": headers, "rows": rows, "errors": errors}
