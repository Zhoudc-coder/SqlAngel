# -*- coding: utf-8 -*-
"""开发用脚本：从上游资料生成程序所需的数据资产。

输入：
  1) DB_Table_Construct/ 下的 52 个 .txt（每表字段清单，文件名可能乱码，真实表名以 FROM 子句为准）
  2) 数据直连程序对应关系.xlsx（分Bin 字段对应关系）

输出（写入 ../data/）：
  tables.json        —— 52 张表注册表（真实表名、全部字段、业务字段、主键/时间字段）
  bin_mapping.json   —— 分Bin 查询的 8 张表级联映射（含新增 2 表、修正笔误）

注意：本脚本只需在资料更新时运行一次，产物随程序打包分发。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 每张表都共享的“公共字段”前缀（这些字段在每张表里重复出现，多为冗余/技术字段）
COMMON_FIELDS = [
    "SN", "TestData", "TestTime", "Result", "Rework", "Equipment", "JsonData",
    "StartTime", "EndTime", "Test_Line", "Test_Fixture", "Test_Cavity",
    "Test_Software_Name", "Test_Software_Version", "STATION_STRING",
    "Cavity_id", "Fixture_id", "full_sn", "Test_Station", "ruler", "FA",
]

CONSTRUCT_DIR = Path("/Users/decheng.zhou/Desktop/working!/1203/DB_Table_Construct")
XLSX_PATH = Path("/Users/decheng.zhou/Desktop/working!/1204/数据直连程序对应关系.xlsx")
OUT_DIR = Path(__file__).resolve().parent.parent / "data"

FIELD_RE = re.compile(r"\[([^\]]+)\]")
FROM_RE = re.compile(r"FROM\s+\[\w+\]\.\[dbo\]\.\[([^\]]+)\]", re.IGNORECASE)


def parse_construct(path: Path) -> tuple[str, list[str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    m = FROM_RE.search(text)
    if not m:
        raise ValueError(f"未找到 FROM 子句：{path.name}")
    table = m.group(1)
    head = text.split("FROM", 1)[0]
    fields = FIELD_RE.findall(head)
    return table, fields


def build_tables() -> list[dict]:
    common = set(COMMON_FIELDS)
    tables = []
    for p in sorted(CONSTRUCT_DIR.glob("*.txt")):
        table, fields = parse_construct(p)
        business = [f for f in fields if f not in common]
        tables.append({
            "name": table,
            "sn_field": "SN",
            "time_field": "TestTime",
            "fields": fields,
            "business_fields": business,
        })
    tables.sort(key=lambda t: t["name"])
    return tables


# 分Bin 各表的“主键字段”与“键类型”（依据需求文字 + 构造文件确认）
TABLE_KEY = {
    "Table_Bracket绑码": {"key_type": "D", "sn_field": "SN", "cs_field": "CS中支撑_Sn"},
    "Table_浮板绑码": {"key_type": "D", "sn_field": "SN"},
    "Table_中框锁螺丝": {"key_type": "D", "sn_field": "SN"},
    "Table_Base触摸屏": {"key_type": "7", "sn_field": "SN"},
    "Table_Base模组绑码": {"key_type": "7", "sn_field": "SN"},
    "Table_CA_CS绑码": {"key_type": "7", "sn_field": "SN"},
    "Table_CS模组绑码": {"key_type": "7", "sn_field": "SN"},
    "Table_CA模组绑码": {"key_type": "M", "sn_field": "SN"},
}


def read_excel_rows() -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb["Sheet1"]
    rows = []
    for r in range(2, ws.max_row + 1):
        out = ws.cell(r, 1).value
        db = ws.cell(r, 2).value
        table = ws.cell(r, 3).value
        key = ws.cell(r, 4).value
        if out is None and db is None and table is None:
            continue
        rows.append({
            "output": ("" if out is None else str(out)).strip(),
            "db": ("" if db is None else str(db)).strip(),
            "table": ("" if table is None else str(table)).strip(),
            "key": ("" if key is None else str(key)).strip(),
        })
    return rows


def build_bin_mapping(tables_by_name: dict) -> dict:
    rows = read_excel_rows()
    # 1) 按来源表顺序聚合字段
    order: list[str] = []
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        if not row["table"]:
            continue
        # 笔误修正：Excel 111 行的 "Table_CS模组绑码Time" 来源被误写为
        # Table_CA模组绑码，实际是 Table_CS模组绑码 的 TestTime。
        if row["output"] == "Table_CS模组绑码Time" and row["table"] == "Table_CA模组绑码":
            row["table"] = "Table_CS模组绑码"
            row["db"] = "TestTime"
            row["key"] = "7结尾9位码"
        if row["table"] not in grouped:
            grouped[row["table"]] = []
            order.append(row["table"])
        grouped[row["table"]].append(row)

    # 2) 在 7码 表组里补入 Excel 缺失的两张表（Base触摸屏 / Base模组绑码）
    extra_7_tables = ["Table_Base触摸屏", "Table_Base模组绑码"]
    if "Table_CA_CS绑码" in order:
        idx = order.index("Table_CA_CS绑码")
        for t in reversed(extra_7_tables):
            order.insert(idx, t)
    else:
        order.extend(extra_7_tables)

    # 3) 生成 steps
    steps = []
    for table in order:
        key_type = TABLE_KEY[table]["key_type"]
        sn_field = TABLE_KEY[table]["sn_field"]
        reg = tables_by_name[table]
        business = reg["business_fields"]
        if table in grouped:
            outputs = [{"db": row["db"], "name": row["output"]} for row in grouped[table]]
        else:
            # Excel 缺失的表：导出 全部业务字段 + TestTime。
            # 为避免与其他表的同名字段冲突，业务字段统一加 "<表名>_" 前缀。
            outputs = [{"db": f, "name": f"{table}_{f}"} for f in business]
            outputs.append({"db": "TestTime", "name": f"{table}Time"})

        # 首表（Table_Bracket绑码）在最前面补两个身份列：Bracket_SN 与 CS_SN。
        # 注意：库里字段名是 [SN]（对应 D 结尾的 Bracket_SN），导出列名改成 Bracket_SN 以免歧义。
        if table == "Table_Bracket绑码":
            outputs = (
                [{"db": "SN", "name": "Bracket_SN"},
                 {"db": "CS中支撑_Sn", "name": "CS中支撑_Sn"}]
                + outputs
            )

        step = {"table": table, "key_type": key_type, "sn_field": sn_field, "outputs": outputs}

        # M 码表（Table_CA模组绑码）需按 SNB/SNC 查两次
        if key_type == "M":
            snb_outputs, snc_outputs = [], []
            for o in outputs:
                name = o["name"]
                if name.endswith("snb"):
                    snb_outputs.append({"db": o["db"], "name": name})
                elif name.endswith("snc"):
                    snc_outputs.append({"db": o["db"], "name": name})
                else:
                    snb_outputs.append({"db": o["db"], "name": name})
            steps.append({
                "table": table, "key_type": "M", "sn_field": sn_field,
                "key_source": "SNB", "suffix": "snb", "outputs": snb_outputs,
            })
            steps.append({
                "table": table, "key_type": "M", "sn_field": sn_field,
                "key_source": "SNC", "suffix": "snc", "outputs": snc_outputs,
            })
        else:
            steps.append(step)

    return {
        "resolve": {
            "table": "Table_Bracket绑码",
            "D": {"sn_field": TABLE_KEY["Table_Bracket绑码"]["sn_field"],
                  "cs_field": TABLE_KEY["Table_Bracket绑码"]["cs_field"]},
            "7": {"sn_field": TABLE_KEY["Table_Bracket绑码"]["cs_field"],
                  "cs_field": TABLE_KEY["Table_Bracket绑码"]["sn_field"]},
        },
        "steps": steps,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    tables = build_tables()
    tables_by_name = {t["name"]: t for t in tables}
    (OUT_DIR / "tables.json").write_text(
        json.dumps(tables, ensure_ascii=False, indent=2), encoding="utf-8")

    bin_mapping = build_bin_mapping(tables_by_name)
    (OUT_DIR / "bin_mapping.json").write_text(
        json.dumps(bin_mapping, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"tables.json: {len(tables)} 张表")
    print(f"bin_mapping.json: {len(bin_mapping['steps'])} 步")
    return 0


if __name__ == "__main__":
    sys.exit(main())
