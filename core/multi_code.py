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

from typing import Callable

from db.connection import DbClient, DbError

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


def _resolve_one(client: DbClient, code: str, code_type: str):
    """把输入码解析成 (Bracket_SN, CS_SN, 匹配字段)。"""
    table, search_fields = INPUT_CATEGORIES[code_type]
    fetch_fields = ["SN", "CS中支撑_Sn"] if table == BRACKET_TABLE else ["SN"]

    row = None
    matched_field = None
    for f in search_fields:
        r = client.fetch_latest_by_sn(table, f, code, fetch_fields)
        if r:
            row = r
            matched_field = f
            break
    if row is None:
        raise DbError(f"在 {table} 中未找到该码（{code}）对应的记录。")

    bracket = cs = ""
    if table == BRACKET_TABLE:
        bracket = str(row.get("SN") or "")
        cs = str(row.get("CS中支撑_Sn") or "")
    elif TABLE_ANCHOR[table] == "bracket":
        bracket = str(row.get("SN") or "")
    else:
        cs = str(row.get("SN") or "")

    # 桥接缺失的锚（通过 Table_Bracket绑码 的 SN <-> CS中支撑_Sn）
    if bracket and not cs:
        r = client.fetch_latest_by_sn(BRACKET_TABLE, "SN", bracket, ["CS中支撑_Sn"])
        cs = str(r.get("CS中支撑_Sn") or "") if r else ""
    elif cs and not bracket:
        r = client.fetch_latest_by_sn(BRACKET_TABLE, "CS中支撑_Sn", cs, ["SN"])
        bracket = str(r.get("SN") or "") if r else ""

    return bracket, cs, matched_field


def _query_outputs(client: DbClient, bracket: str, cs: str, selected_categories: set,
                   input_category=None, input_field=None, input_code=""):
    """从锚查询所有勾选类别的码，返回 {表头: 值}。

    若输入码类别恰好被勾选，则输入码所在的字段直接用输入码，不重复查库。
    """
    # 需要查询的表 → 字段集合（跳过输入码自己的字段）
    tables_fields: dict[str, set] = {}
    for _header, category, table, field in OUTPUT_COLUMNS:
        if category not in selected_categories or table is None:
            continue
        if category == input_category and field == input_field:
            continue
        tables_fields.setdefault(table, set()).add(field)
    if "SN48" in selected_categories:
        if not (input_category == "SN48" and input_field == "明码"):
            tables_fields.setdefault(CUODONG_TABLE, set()).add("明码")

    row_cache: dict[str, dict] = {}
    for table, fields in tables_fields.items():
        anchor_type = TABLE_ANCHOR[table]
        anchor = bracket if anchor_type == "bracket" else cs
        if not anchor:
            row_cache[table] = {}
            continue
        row = client.fetch_latest_by_sn(table, "SN", anchor, list(fields))
        row_cache[table] = row or {}

    result: dict[str, str] = {}
    if "SN48" in selected_categories:
        if input_category == "SN48" and input_field == "明码":
            result["48位SN"] = input_code
        else:
            result["48位SN"] = str(row_cache.get(CUODONG_TABLE, {}).get("明码") or "")
    for header, category, table, field in OUTPUT_COLUMNS:
        if category not in selected_categories:
            continue
        if table is None:
            result[header] = bracket if field == "bracket" else cs
        elif category == input_category and field == input_field:
            result[header] = input_code
        else:
            result[header] = str(row_cache.get(table, {}).get(field) or "")
    return result


def run_multi_code(client: DbClient, codes: list[str], selected_categories: list[str],
                   forced_type: str | None = None,
                   include_input_code: bool = True,
                   progress: ProgressFn | None = None) -> dict:
    """执行多码转换。

    selected_categories: 用户勾选的类别 key 列表。
    include_input_code: 是否在首列加“输入码”。
    forced_type: 若由列标题识别出类别则传入（整列同类）；否则逐码按特征识别。

    返回 {"headers", "rows", "errors"}。
    """
    sel = set(selected_categories)

    headers: list[str] = []
    if include_input_code:
        headers.append("输入码")
    if "SN48" in sel:
        headers.append("48位SN")
    for header, category, _table, _field in OUTPUT_COLUMNS:
        if category in sel:
            headers.append(header)

    rows: list[list] = []
    errors: list[dict] = []
    total = len(codes)

    for idx, raw in enumerate(codes):
        code = (raw or "").strip()
        if progress:
            progress(idx + 1, total, f"转换 {code}")
        row_out: list[str] = []
        try:
            if not code:
                raise DbError("空码，跳过。")
            code_type = forced_type or detect_code_type_by_value(code)
            if code_type is None:
                raise DbError(f"无法识别的码类型（{code}）。")
            bracket, cs, matched_field = _resolve_one(client, code, code_type)
            values = _query_outputs(client, bracket, cs, sel,
                                    input_category=code_type,
                                    input_field=matched_field,
                                    input_code=code)
            for header in headers:
                if header == "输入码":
                    row_out.append(code)
                else:
                    row_out.append(values.get(header, ""))
        except DbError as exc:
            errors.append({"code": code, "error": str(exc)})
            for header in headers:
                row_out.append(code if header == "输入码" else "")
        rows.append(row_out)

    return {"headers": headers, "rows": rows, "errors": errors}
