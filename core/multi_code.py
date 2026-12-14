# -*- coding: utf-8 -*-
"""多码转换：在多类码之间互相转换。

支持 11 类码（含 48位SN）。通过 Bracket_SN / CS_SN 两个“锚”把分散在各表中的码关联起来：
  - Table_Bracket绑码：SN=Bracket_SN(D结尾)，CS中支撑_Sn=CS_SN(7结尾)，及各类 Bracket_* 业务码；
  - Table_CA_CS绑码：SN=CS_SN(7结尾)，SNB/SNC=Slider_SN(M结尾)；
  - Table_CS模组绑码：SN=CS_SN(7结尾)，及 Swing_Arm / Arm_Base / Swing_Arm_Mirror 业务码；
  - Table_浮板绑码：SN=Bracket_SN(D结尾)，SN_Floor_L/R=Sink_Floor_SN(18位 A/B结尾)；
  - Table_搓动码绑码：SN=Bracket_SN(D结尾)，明码=48位SN。
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Callable

from db.connection import CODE_LOOKUP_SCAN_BATCH_SIZE, DbClient, DbError

ProgressFn = Callable[[int, int, str], None]

BRACKET_TABLE = "Table_Bracket绑码"
CUODONG_TABLE = "Table_搓动码绑码"
CA_CS_TABLE = "Table_CA_CS绑码"
CS_MODULE_TABLE = "Table_CS模组绑码"
FUBAN_TABLE = "Table_浮板绑码"

# 表 → 主键锚类型（"bracket"=Bracket_SN，"cs"=CS_SN）
TABLE_ANCHOR = {
    BRACKET_TABLE: "bracket",
    CUODONG_TABLE: "bracket",
    CA_CS_TABLE: "cs",
    CS_MODULE_TABLE: "cs",
    FUBAN_TABLE: "bracket",
}

# 输出列顺序（固定；48位SN 勾选时排最前）
# 每项 (表头, 类别key, 表, 字段)；表为 None 表示直接用锚值("bracket"/"cs")
OUTPUT_COLUMNS = [
    ("Bracket_SN", "Bracket_SN", None, "bracket"),
    ("CS_SN", "CS_SN", None, "cs"),
    ("SNB", "Slider_SN", CA_CS_TABLE, "SNB"),
    ("SNC", "Slider_SN", CA_CS_TABLE, "SNC"),
    ("Bracket_MD_S_C2177P602__Sn", "Bracket_MD_S_C2177P602__Sn", BRACKET_TABLE, "Bracket_MD_S_C2177P602__Sn"),
    ("Bracket_TB_S_C2177P603__Sn", "Bracket_TB_S_C2177P603__Sn", BRACKET_TABLE, "Bracket_TB_S_C2177P603__Sn"),
    ("Bracket_TB_N_C2177P605__Sn", "Bracket_TB_N_C2177P605__Sn", BRACKET_TABLE, "Bracket_TB_N_C2177P605__Sn"),
    ("Swing_Arm_C2177P614-2__Sn", "Swing_Arm_C2177P614", CS_MODULE_TABLE, "Swing_Arm_C2177P614-2__Sn"),
    ("Arm_Base_C2177P606-2__Sn", "Arm_Base_C2177P606", CS_MODULE_TABLE, "Arm_Base_C2177P606-2__Sn"),
    ("Swing_Arm_Mirror_C2177P615-2__Sn", "Swing_Arm_Mirror_C2177P615", CS_MODULE_TABLE, "Swing_Arm_Mirror_C2177P615-2__Sn"),
    ("Swing_Arm_Mirror_C2177P615-1__Sn", "Swing_Arm_Mirror_C2177P615", CS_MODULE_TABLE, "Swing_Arm_Mirror_C2177P615-1__Sn"),
    ("Arm_Base_C2177P606-1__Sn", "Arm_Base_C2177P606", CS_MODULE_TABLE, "Arm_Base_C2177P606-1__Sn"),
    ("Swing_Arm_C2177P614-1__Sn", "Swing_Arm_C2177P614", CS_MODULE_TABLE, "Swing_Arm_C2177P614-1__Sn"),
    ("SN_Floor_L", "Sink_Floor_SN", FUBAN_TABLE, "SN_Floor_L"),
    ("SN_Floor_R", "Sink_Floor_SN", FUBAN_TABLE, "SN_Floor_R"),
]

# 48位SN 列（勾选时排最前）
SN48_COLUMN = ("48位SN", "SN48", CUODONG_TABLE, "明码")

# 输入类别：类别key -> (表, 搜索字段列表)
INPUT_CATEGORIES = {
    "Bracket_SN": (BRACKET_TABLE, ["SN"]),
    "CS_SN": (BRACKET_TABLE, ["CS中支撑_Sn"]),
    "SN48": (CUODONG_TABLE, ["明码"]),
    "Slider_SN": (CA_CS_TABLE, ["SNB", "SNC"]),
    "Bracket_MD_S_C2177P602__Sn": (BRACKET_TABLE, ["Bracket_MD_S_C2177P602__Sn"]),
    "Bracket_TB_S_C2177P603__Sn": (BRACKET_TABLE, ["Bracket_TB_S_C2177P603__Sn"]),
    "Bracket_TB_N_C2177P605__Sn": (BRACKET_TABLE, ["Bracket_TB_N_C2177P605__Sn"]),
    "Swing_Arm_C2177P614": (CS_MODULE_TABLE, ["Swing_Arm_C2177P614-2__Sn", "Swing_Arm_C2177P614-1__Sn"]),
    "Arm_Base_C2177P606": (CS_MODULE_TABLE, ["Arm_Base_C2177P606-2__Sn", "Arm_Base_C2177P606-1__Sn"]),
    "Swing_Arm_Mirror_C2177P615": (CS_MODULE_TABLE, ["Swing_Arm_Mirror_C2177P615-2__Sn", "Swing_Arm_Mirror_C2177P615-1__Sn"]),
    "Sink_Floor_SN": (FUBAN_TABLE, ["SN_Floor_L", "SN_Floor_R"]),
}

# 类别显示名（勾选列表顺序）
CATEGORY_LABELS = [
    ("SN48", "48位SN"),
    ("Bracket_SN", "Bracket_SN"),
    ("CS_SN", "CS_SN"),
    ("Slider_SN", "Slider_SN"),
    ("Bracket_MD_S_C2177P602__Sn", "Bracket_MD_S_C2177P602__Sn"),
    ("Bracket_TB_S_C2177P603__Sn", "Bracket_TB_S_C2177P603__Sn"),
    ("Bracket_TB_N_C2177P605__Sn", "Bracket_TB_N_C2177P605__Sn"),
    ("Swing_Arm_C2177P614", "Swing_Arm_C2177P614"),
    ("Arm_Base_C2177P606", "Arm_Base_C2177P606"),
    ("Swing_Arm_Mirror_C2177P615", "Swing_Arm_Mirror_C2177P615"),
    ("Sink_Floor_SN", "Sink_Floor_SN"),
]

# 表头别名（导入时识别列）
CATEGORY_ALIASES = {
    "SN48": ["48位SN", "明码", "产品序列号", "Serial Number", "48位"],
    "Bracket_SN": ["Bracket_SN", "bracket sn", "Bracket SN", "Bracket", "bracket", "支架SN", "支架序列号"],
    "CS_SN": ["CS_SN", "cs sn", "CS SN", "CS中支撑_Sn", "CS_Sn", "CS", "cs", "CS序列号"],
    "Slider_SN": ["Slider_SN", "SNB", "SNC"],
    "Bracket_MD_S_C2177P602__Sn": ["Bracket_MD_S_C2177P602__Sn"],
    "Bracket_TB_S_C2177P603__Sn": ["Bracket_TB_S_C2177P603__Sn"],
    "Bracket_TB_N_C2177P605__Sn": ["Bracket_TB_N_C2177P605__Sn"],
    "Swing_Arm_C2177P614": ["Swing_Arm_C2177P614-2__Sn", "Swing_Arm_C2177P614-1__Sn", "Swing_Arm_C2177P614"],
    "Arm_Base_C2177P606": ["Arm_Base_C2177P606-2__Sn", "Arm_Base_C2177P606-1__Sn", "Arm_Base_C2177P606"],
    "Swing_Arm_Mirror_C2177P615": ["Swing_Arm_Mirror_C2177P615-2__Sn", "Swing_Arm_Mirror_C2177P615-1__Sn", "Swing_Arm_Mirror_C2177P615"],
    "Sink_Floor_SN": ["Sink_Floor_SN", "SN_Floor_L", "SN_Floor_R"],
}

# 识别顺序（表头识别优先级）
CODE_ORDER = [
    "SN48", "Bracket_SN", "CS_SN", "Slider_SN",
    "Bracket_MD_S_C2177P602__Sn", "Bracket_TB_S_C2177P603__Sn", "Bracket_TB_N_C2177P605__Sn",
    "Swing_Arm_C2177P614", "Arm_Base_C2177P606", "Swing_Arm_Mirror_C2177P615", "Sink_Floor_SN",
]

# 9 位码结尾字符 -> 类别
_SUFFIX_MAP = {
    "D": "Bracket_SN",
    "7": "CS_SN",
    "M": "Slider_SN",
    "E": "Bracket_MD_S_C2177P602__Sn",
    "C": "Bracket_TB_S_C2177P603__Sn",
    "B": "Bracket_TB_N_C2177P605__Sn",
    "H": "Swing_Arm_C2177P614",
    "9": "Arm_Base_C2177P606",
    "I": "Swing_Arm_Mirror_C2177P615",
}


def detect_code_type_by_value(code: str) -> str | None:
    """按码特征（长度/结尾字符）判断码类别。"""
    c = (code or "").strip()
    n = len(c)
    if n == 48:
        return "SN48"
    if n == 18 and c[-1].upper() in ("A", "B"):
        return "Sink_Floor_SN"
    if n == 9:
        return _SUFFIX_MAP.get(c[-1].upper())
    return None


def detect_code_type_by_header(headers, sn_aliases=None):
    """按列标题识别码类别，返回 (列索引, 类别key, 表头) 或 None。"""
    aliases = {k: list(v) for k, v in CATEGORY_ALIASES.items()}
    if sn_aliases:
        for kind in ("Bracket_SN", "CS_SN", "SN48"):
            extra = sn_aliases.get(kind) or []
            for a in extra:
                a = str(a).strip()
                if a and a.lower() not in {str(x).lower() for x in aliases.get(kind, [])}:
                    aliases.setdefault(kind, []).append(a)
    for kind in CODE_ORDER:
        alias_set = {str(a).strip().lower() for a in aliases.get(kind, []) if str(a).strip()}
        for i, h in enumerate(headers):
            if h is not None and str(h).strip().lower() in alias_set:
                return i, kind, str(h).strip()
    return None


@dataclass(slots=True)
class _Conversion:
    code: str
    category: str | None
    row: list[str]
    bracket: str = ""
    cs: str = ""
    matched_field: str = ""
    error: str = ""


# (输出列位置, 码类别, 数据表字段)
OutputField = tuple[int, str, str]


def _read_codes(client: DbClient, table: str, field: str, keys: Iterable[str],
                fields: list[str]) -> tuple[dict[str, dict], dict[str, str]]:
    batch_lookup = getattr(client, "fetch_latest_code_rows", None)
    if batch_lookup is not None:
        return batch_lookup(table, field, keys, fields)

    # 兼容已有的单码查询适配器。桌面程序使用 DbClient 的批量接口。
    rows, errors = {}, {}
    for key in dict.fromkeys(keys):
        try:
            row = client.fetch_latest_by_sn(table, field, key, fields)
        except DbError as exc:
            errors[key] = str(exc)
        else:
            if row:
                rows[key] = row
    return rows, errors


def _resolve_inputs(client: DbClient, items: list[_Conversion]) -> None:
    groups: dict[str, list[_Conversion]] = {}
    for item in items:
        if item.category is not None and not item.error:
            groups.setdefault(item.category, []).append(item)

    for category, pending in groups.items():
        table, search_fields = INPUT_CATEGORIES[category]
        fields = ["SN", "CS中支撑_Sn"] if table == BRACKET_TABLE else ["SN"]
        # 多字段的码沿用固定优先级。只有前一字段未命中的码才查下一字段。
        for field in search_fields:
            if not pending:
                break
            hits, failures = _read_codes(client, table, field,
                                         (item.code for item in pending), fields)
            missing = []
            for item in pending:
                if item.code in failures:
                    item.error = failures[item.code]
                    continue
                row = hits.get(item.code)
                if row is None:
                    missing.append(item)
                    continue
                item.matched_field = field
                if TABLE_ANCHOR[table] == "bracket":
                    item.bracket = str(row.get("SN") or "")
                    if table == BRACKET_TABLE:
                        item.cs = str(row.get("CS中支撑_Sn") or "")
                else:
                    item.cs = str(row.get("SN") or "")
            pending = missing

        for item in pending:
            item.error = f"在 {table} 中未找到该码（{item.code}）对应的记录。"


def _resolve_brackets(client: DbClient, items: list[_Conversion]) -> None:
    pending = [item for item in items if not item.error and item.cs and not item.bracket]
    if not pending:
        return
    hits, failures = _read_codes(client, BRACKET_TABLE, "CS中支撑_Sn",
                                 (item.cs for item in pending), ["SN"])
    for item in pending:
        item.error = failures.get(item.cs, "")
        item.bracket = str(hits.get(item.cs, {}).get("SN") or "")


def _fill_table_outputs(client: DbClient, items: list[_Conversion], table: str,
                        columns: list[OutputField], bridge_cs: bool = False) -> None:
    # Bracket 表按 SN 取业务字段时，同时补查缺失的 CS 锚。
    anchor_type = TABLE_ANCHOR[table]
    targets = []
    for item in items:
        if item.error:
            continue
        anchor = item.bracket if anchor_type == "bracket" else item.cs
        needs_fields = any((category, field) != (item.category, item.matched_field)
                           for _, category, field in columns)
        if anchor and (needs_fields or (bridge_cs and not item.cs)):
            targets.append((item, anchor))
    if not targets:
        return

    fields = list(dict.fromkeys(field for _, _, field in columns))
    if bridge_cs and any(not item.cs for item, _ in targets):
        fields.append("CS中支撑_Sn")
    hits, failures = _read_codes(client, table, "SN", (key for _, key in targets), fields)
    for item, key in targets:
        if key in failures:
            item.error = failures[key]
            continue
        row = hits.get(key, {})
        if bridge_cs and not item.cs:
            item.cs = str(row.get("CS中支撑_Sn") or "")
        for position, category, field in columns:
            if (category, field) != (item.category, item.matched_field):
                item.row[position] = str(row.get(field) or "")


def run_multi_code(client: DbClient, codes: list[str], selected_categories: list[str],
                   forced_type: str | None = None,
                   include_input_code: bool = True,
                   progress: ProgressFn | None = None) -> dict:
    """批量解析输入和关联锚，按原输入顺序返回转换行和错误。"""
    selected = set(selected_categories)
    columns = [column for column in (SN48_COLUMN, *OUTPUT_COLUMNS)
               if column[1] in selected]
    headers = (["输入码"] if include_input_code else []) + [column[0] for column in columns]
    outputs_by_table: dict[str, list[OutputField]] = {}
    anchor_outputs: list[OutputField] = []
    needs: set[str] = set()
    for position, (_, category, table, field) in enumerate(columns, start=int(include_input_code)):
        if table is None:
            anchor_outputs.append((position, category, field))
            needs.add(field)
        else:
            outputs_by_table.setdefault(table, []).append((position, category, field))
            needs.add(TABLE_ANCHOR[table])

    rows: list[list[str]] = []
    errors: list[dict[str, str]] = []
    total = len(codes)
    for start in range(0, total, CODE_LOOKUP_SCAN_BATCH_SIZE):
        batch = codes[start:start + CODE_LOOKUP_SCAN_BATCH_SIZE]
        end = start + len(batch)
        if progress:
            progress(start, total, f"匹配输入码（第 {start + 1}–{end} 条）")
        items = []
        for raw in batch:
            code = (raw or "").strip()
            category = forced_type or detect_code_type_by_value(code)
            item = _Conversion(code, category, [""] * len(headers))
            if include_input_code:
                item.row[0] = code
            if not code:
                item.error = "空码，跳过。"
            elif category not in INPUT_CATEGORIES:
                item.error = f"无法识别的码类型（{code}）。"
            items.append(item)

        _resolve_inputs(client, items)
        if "bracket" in needs:
            if progress:
                progress(start, total, "查找 Bracket 关联码")
            _resolve_brackets(client, items)
        if "cs" in needs or BRACKET_TABLE in outputs_by_table:
            if progress:
                progress(start, total, f"查询 {BRACKET_TABLE}")
            _fill_table_outputs(client, items, BRACKET_TABLE,
                                outputs_by_table.get(BRACKET_TABLE, []), "cs" in needs)
        for table, table_columns in outputs_by_table.items():
            if table != BRACKET_TABLE:
                if progress:
                    progress(start, total, f"查询 {table}")
                _fill_table_outputs(client, items, table, table_columns)

        for item in items:
            if item.error:
                errors.append({"code": item.code, "error": item.error})
                item.row[int(include_input_code):] = [""] * len(columns)
            else:
                for position, _, anchor in anchor_outputs:
                    item.row[position] = item.bracket if anchor == "bracket" else item.cs
                for position, (_, category, table, field) in enumerate(
                    columns, start=int(include_input_code)
                ):
                    if table is not None and (category, field) == (item.category, item.matched_field):
                        item.row[position] = item.code
            rows.append(item.row)
        if progress:
            progress(end, total, "已完成本批转换")

    return {"headers": headers, "rows": rows, "errors": errors}
