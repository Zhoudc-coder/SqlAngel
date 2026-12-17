# -*- coding: utf-8 -*-
"""核心逻辑冒烟测试（不依赖 SQL Server / PySide6 / pyodbc）。

用 FakeClient 模拟数据库，验证：
  - 数据资产加载（52 表 + 分Bin 185 列）
  - 码类型识别
  - 分Bin 级联查询逻辑（D码/7码 入口、SNB/SNC 二次查询、错误处理）
  - config 读写
  - xlsx / csv 导出
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.defaults import build_default_config  # noqa: E402
from config.schema import load_config, save_config  # noqa: E402
from core.bin_query import detect_code_type, run_bin_query  # noqa: E402
from core.convert import format_cell, datetime_to_serial, serial_to_datetime  # noqa: E402
from core.time_query import drop_empty_columns, run_time_query  # noqa: E402
from core.import_sn import detect_sn_column, extract_sns, read_table_file  # noqa: E402
from db.connection import CancelledError  # noqa: E402
from core.multi_code import (  # noqa: E402
    CATEGORY_LABELS, detect_code_type_by_value, detect_code_type_by_header,
    run_multi_code,
)
from core.custom_query import (  # noqa: E402
    detect_input_column, find_column_by_header, run_custom_query,
)
from core.multi_table import run_multi_table_query  # noqa: E402
from core import exporter  # noqa: E402
from core.registry import get_registry  # noqa: E402


class FakeClient:
    """模拟 DbClient，按 (表, 字段值) 匹配返回一行。"""

    def __init__(self, tables: dict[str, list[dict]]):
        self.tables = tables

    def fetch_latest_by_sn(self, table, sn_field, sn_value, fields):
        for row in self.tables.get(table, []):
            if str(row.get(sn_field, "")) == str(sn_value):
                return {f: row.get(f, "") for f in fields}
        return None


def _build_fake_client() -> FakeClient:
    tables = {
        "Table_Bracket绑码": [
            {"SN": "ABC00001D", "CS中支撑_Sn": "ABC000017",
             "Bracket_MD_S_C2177P602__Sn": "B1", "配料号S_AH": "L1",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_浮板绑码": [
            {"SN": "ABC00001D", "SN_Floor_L": "FL", "SN_Floor_R": "FR",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_中框锁螺丝": [
            {"SN": "ABC00001D", "ZK-R": "R1", "ZK-L": "L1", "MaxTorque_1": "1.2",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_Base触摸屏": [
            {"SN": "ABC000017", "CS+ARM_BASE（C2177P306）-A": "Bin2# 0.501-0.510",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_Base模组绑码": [
            {"SN": "ABC000017", "Swing_Arm_Mid_C2177P630-1__Sn": "M1",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_CA_CS绑码": [
            {"SN": "ABC000017", "SNB": "ABC00001M", "SNC": "ABC00002M",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_CS模组绑码": [
            {"SN": "ABC000017", "Grade": "A", "配料号N": "N1",
             "TestTime": "2026-06-01 08:00:00"},
        ],
        "Table_CA模组绑码": [
            {"SN": "ABC00001M", "Slider_Outer_C2177P891__厚度": "2.5",
             "TestTime": "2026-06-01 08:00:00"},
            {"SN": "ABC00002M", "Slider_Outer_C2177P891__厚度": "3.5",
             "TestTime": "2026-06-01 08:00:00"},
        ],
    }
    return FakeClient(tables)


class TestDetectCodeType(unittest.TestCase):
    def test_types(self):
        self.assertEqual(detect_code_type("ABC00001D"), "D")
        self.assertEqual(detect_code_type("ABC000017"), "7")
        self.assertEqual(detect_code_type("ABC00001M"), "M")
        self.assertEqual(detect_code_type(""), None)
        self.assertEqual(detect_code_type("ABC00001X"), None)


class TestRegistry(unittest.TestCase):
    def test_tables_and_headers(self):
        reg = get_registry()
        self.assertEqual(len(reg.tables), 52)
        headers = reg.bin_headers(include_query_code=False)
        self.assertEqual(len(headers), 185)
        self.assertEqual(headers[0], "Bracket_SN")
        self.assertEqual(headers[1], "CS中支撑_Sn")
        self.assertEqual(len(set(headers)), len(headers))


class TestBinQuery(unittest.TestCase):
    def setUp(self):
        self.reg = get_registry()
        self.client = _build_fake_client()

    def _col(self, headers, rows, name):
        i = headers.index(name)
        return [r[i] for r in rows]

    def test_d_code_entry(self):
        res = run_bin_query(self.client, self.reg, ["ABC00001D"], include_query_code=True)
        self.assertEqual(len(res["errors"]), 0)
        headers, rows = res["headers"], res["rows"]
        self.assertEqual(headers[0], "查询码")
        self.assertEqual(self._col(headers, rows, "Bracket_SN"), ["ABC00001D"])
        self.assertEqual(self._col(headers, rows, "CS中支撑_Sn"), ["ABC000017"])
        self.assertEqual(self._col(headers, rows, "SN_Floor_L"), ["FL"])
        self.assertEqual(self._col(headers, rows, "SNB"), ["ABC00001M"])
        self.assertEqual(self._col(headers, rows, "SNC"), ["ABC00002M"])
        self.assertEqual(self._col(headers, rows, "Slider_Outer_C2177P891__厚度snb"), ["2.5"])
        self.assertEqual(self._col(headers, rows, "Slider_Outer_C2177P891__厚度snc"), ["3.5"])
        self.assertEqual(self._col(headers, rows, "Table_Base触摸屏_CS+ARM_BASE（C2177P306）-A"),
                         ["Bin2# 0.501-0.510"])

    def test_7_code_entry(self):
        res = run_bin_query(self.client, self.reg, ["ABC000017"], include_query_code=False)
        headers, rows = res["headers"], res["rows"]
        self.assertEqual(self._col(headers, rows, "Bracket_SN"), ["ABC00001D"])
        self.assertEqual(self._col(headers, rows, "CS中支撑_Sn"), ["ABC000017"])

    def test_bad_code(self):
        res = run_bin_query(self.client, self.reg, ["ABC00001X"], include_query_code=True)
        self.assertEqual(len(res["errors"]), 1)
        self.assertEqual(len(res["rows"][0]), len(res["headers"]))

    def test_bin_groups_mixed_inputs_and_reports_only_completed_rows(self):
        codes = ["ABC00001D", "ABC000017", "ABC00001D", "ABC00001X", "ABC00009D"]
        expected = run_bin_query(self.client, self.reg, codes)
        calls = []
        actual_progress = []
        fixture = self.client

        class BatchClient:
            def fetch_latest_code_rows(self, table, sn_field, keys, fields):
                keys = list(dict.fromkeys(keys))
                calls.append((table, sn_field, keys))
                rows = {key: fixture.fetch_latest_by_sn(table, sn_field, key, fields)
                        for key in keys}
                return {key: row for key, row in rows.items() if row is not None}, {}

        with patch("core.bin_query.BIN_BATCH_SIZE", 3):
            result = run_bin_query(BatchClient(), self.reg, codes,
                                   progress=lambda *args: actual_progress.append(args))
        self.assertEqual(result["rows"], expected["rows"])
        self.assertEqual(result["errors"], expected["errors"])
        self.assertEqual([cur for cur, _, msg in actual_progress if msg == "已完成分Bin查询"],
                         [3, 5])
        self.assertEqual(calls[0][2], ["ABC00001D"])
        self.assertEqual(len(calls), 12)

    def test_failed_bin_step_preserves_fields_already_returned(self):
        fixture = self.client

        class BatchClient:
            def fetch_latest_code_rows(self, table, sn_field, keys, fields):
                if table == "Table_中框锁螺丝":
                    return {}, dict.fromkeys(keys, "查询超时")
                return {key: fixture.fetch_latest_by_sn(table, sn_field, key, fields)
                        for key in keys}, {}

        result = run_bin_query(BatchClient(), self.reg, ["ABC00001D"])
        row = dict(zip(result["headers"], result["rows"][0]))
        self.assertEqual(row["SN_Floor_L"], "FL")
        self.assertEqual(row["SNB"], "")
        self.assertEqual(result["errors"][0]["error"], "查询超时")


class TestConfig(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            save_config(build_default_config(), p)
            cfg = load_config(p)
            self.assertEqual(cfg["connection"]["port"], 1433)

    def test_partial_merge(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(json.dumps({"connection": {"server": "10.0.0.1"}}), encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg["connection"]["server"], "10.0.0.1")
            self.assertEqual(cfg["connection"]["port"], 1433)
            self.assertTrue("output_dir" in cfg["app"])


class TestExporter(unittest.TestCase):
    def _data(self):
        headers = ["SN", "值"]
        rows = [["A", 1.5], ["B", None], ["C", "中文"]]
        return headers, rows

    def test_csv(self):
        headers, rows = self._data()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "out.csv"
            exporter.save_csv(p, headers, rows)
            raw = p.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            text = p.read_text(encoding="utf-8-sig")
            self.assertIn("中文", text)

    def test_xlsx(self):
        headers, rows = self._data()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "out.xlsx"
            exporter.save_xlsx(p, [("Sheet1", headers, rows), ("表/2", headers, rows)])
            import openpyxl
            wb = openpyxl.load_workbook(p, data_only=True)
            self.assertIn("Sheet1", wb.sheetnames)
            self.assertEqual(wb["Sheet1"].cell(2, 2).value, 1.5)
            self.assertEqual(wb["Sheet1"].cell(4, 2).value, "中文")


class TestDateFormat(unittest.TestCase):
    def test_float_serial_to_datetime(self):
        self.assertEqual(format_cell("TestTime", 0), "1900-01-01 00:00:00")
        out = format_cell("TestTime", 46363.5)
        self.assertRegex(out, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

    def test_serial_conversions(self):
        import datetime as dt
        # 起始日：序列号 0 = 1900-01-01（SQL Server float 约定）
        self.assertEqual(serial_to_datetime(0, "1900-01-01"), dt.datetime(1900, 1, 1))
        self.assertEqual(datetime_to_serial(dt.datetime(1900, 1, 1), "1900-01-01"), 0.0)
        # 整天精确（round-trip）
        d = dt.datetime(2026, 12, 7)
        s = datetime_to_serial(d, "1900-01-01")
        self.assertEqual(serial_to_datetime(s, "1900-01-01"), d)

    def test_datetime_object(self):
        import datetime as dt
        self.assertEqual(format_cell("TestTime", dt.datetime(2026, 12, 1, 8, 34, 13)),
                         "2026-12-01 08:34:13")

    def test_non_date_field_untouched(self):
        self.assertEqual(format_cell("MaxTorque_1", 1.5), 1.5)
        self.assertEqual(format_cell("TestTime", "2026-06-09 19:29:28.590"),
                         "2026-06-09 19:29:28.590")


class TestDropEmptyColumns(unittest.TestCase):
    def test_drops_all_empty(self):
        headers = ["SN", "最大值", "对应角度", "Angle"]
        rows = [["A", None, "", 1.5], ["B", None, "", 2.5]]
        new_headers, new_rows, dropped = drop_empty_columns(headers, rows)
        self.assertEqual(new_headers, ["SN", "Angle"])
        self.assertEqual(dropped, ["最大值", "对应角度"])
        self.assertEqual(new_rows, [["A", 1.5], ["B", 2.5]])

    def test_keeps_partially_empty(self):
        headers = ["SN", "值"]
        rows = [["A", 1.0], ["B", None]]
        new_headers, new_rows, dropped = drop_empty_columns(headers, rows)
        self.assertEqual(new_headers, ["SN", "值"])
        self.assertEqual(dropped, [])


class TestExcludeTestData(unittest.TestCase):
    def test_all_fields_excludes_testdata(self):
        reg = get_registry()
        checked = 0
        for t in reg.tables:
            if "TestData" in t["fields"]:
                self.assertNotIn("TestData", reg.useful_fields(t, include_all=True))
                checked += 1
        self.assertGreater(checked, 0)


class TestSnImport(unittest.TestCase):
    def setUp(self):
        self.aliases = {
            "Bracket_SN": ["Bracket_SN", "bracket sn", "Bracket", "支架SN"],
            "CS_SN": ["CS_SN", "cs sn", "CS中支撑_Sn", "CS"],
        }

    def test_detect_bracket(self):
        idx, kind, header = detect_sn_column(["SN", "bracket sn", "CS_SN"], self.aliases)
        self.assertEqual(idx, 1)
        self.assertEqual(kind, "Bracket_SN")

    def test_detect_cs(self):
        idx, kind, header = detect_sn_column(["SN", "CS中支撑_Sn", "x"], self.aliases)
        self.assertEqual(idx, 1)
        self.assertEqual(kind, "CS_SN")

    def test_detect_case_insensitive(self):
        idx, kind, header = detect_sn_column(["BRACKET", "xx"], self.aliases)
        self.assertEqual(idx, 0)
        self.assertEqual(kind, "Bracket_SN")

    def test_detect_none(self):
        self.assertIsNone(detect_sn_column(["SN", "Other"], self.aliases))

    def test_extract_fallback_first_col(self):
        headers = ["SN", "other"]
        rows = [["A", 1], ["", 2], ["B", 3], ["A", 4]]
        sns, col, fallback = extract_sns(headers, rows, self.aliases)
        self.assertEqual(sns, ["A", "B"])
        self.assertTrue(fallback)
        self.assertIsNone(col)

    def test_extract_detected_col(self):
        headers = ["其他", "CS_SN"]
        rows = [["x", "HYP01"], ["y", ""], ["z", "HYP02"], ["w", "HYP01"]]
        sns, col, fallback = extract_sns(headers, rows, self.aliases)
        self.assertEqual(sns, ["HYP01", "HYP02"])
        self.assertFalse(fallback)
        self.assertEqual(col, "CS_SN")


class TestMultiCode(unittest.TestCase):
    def setUp(self):
        self.aliases = {
            "Bracket_SN": ["Bracket_SN", "bracket"],
            "CS_SN": ["CS_SN", "CS中支撑_Sn"],
            "SN48": ["明码", "48位SN", "Serial Number"],
        }

    def test_detect_value(self):
        self.assertEqual(detect_code_type_by_value("ABC00001D"), "Bracket_SN")
        self.assertEqual(detect_code_type_by_value("ABC000017"), "CS_SN")
        self.assertEqual(detect_code_type_by_value("A" * 48), "SN48")
        self.assertEqual(detect_code_type_by_value("ABC00001M"), "Slider_SN")
        self.assertEqual(detect_code_type_by_value("ABC00001E"), "Bracket_MD_S_C2177P602__Sn")
        self.assertEqual(detect_code_type_by_value("ABC00001C"), "Bracket_TB_S_C2177P603__Sn")
        self.assertEqual(detect_code_type_by_value("ABC00001B"), "Bracket_TB_N_C2177P605__Sn")
        self.assertEqual(detect_code_type_by_value("ABC00001H"), "Swing_Arm_C2177P614")
        self.assertEqual(detect_code_type_by_value("ABC000019"), "Arm_Base_C2177P606")
        self.assertEqual(detect_code_type_by_value("ABC00001I"), "Swing_Arm_Mirror_C2177P615")
        self.assertEqual(detect_code_type_by_value("1" * 17 + "A"), "Sink_Floor_SN")
        self.assertIsNone(detect_code_type_by_value("ABC"))
        self.assertIsNone(detect_code_type_by_value("ABC00001X"))

    def test_detect_header(self):
        self.assertEqual(detect_code_type_by_header(["SN", "明码"], self.aliases)[1], "SN48")
        self.assertEqual(detect_code_type_by_header(["CS中支撑_Sn"], self.aliases)[1], "CS_SN")
        self.assertEqual(detect_code_type_by_header(["Bracket"], self.aliases)[1], "Bracket_SN")
        self.assertEqual(detect_code_type_by_header(["SNB"], self.aliases)[1], "Slider_SN")
        self.assertIsNone(detect_code_type_by_header(["SN"], self.aliases))

    def _client(self):
        class Client:
            def __init__(self):
                self.tables = {
                    "Table_Bracket绑码": [{
                        "SN": "ABC00001D", "CS中支撑_Sn": "ABC000017",
                        "Bracket_MD_S_C2177P602__Sn": "ABC00001E",
                        "Bracket_TB_S_C2177P603__Sn": "ABC00001C",
                        "Bracket_TB_N_C2177P605__Sn": "ABC00001B",
                    }],
                    "Table_搓动码绑码": [{"SN": "ABC00001D", "明码": "M" * 48}],
                    "Table_CA_CS绑码": [{"SN": "ABC000017", "SNB": "ABC00001M", "SNC": "ABC00002M"}],
                    "Table_CS模组绑码": [{
                        "SN": "ABC000017",
                        "Swing_Arm_C2177P614-2__Sn": "ABC00002H",
                        "Swing_Arm_C2177P614-1__Sn": "ABC00001H",
                        "Arm_Base_C2177P606-2__Sn": "ABC000029",
                        "Arm_Base_C2177P606-1__Sn": "ABC000019",
                        "Swing_Arm_Mirror_C2177P615-2__Sn": "ABC00002I",
                        "Swing_Arm_Mirror_C2177P615-1__Sn": "ABC00001I",
                    }],
                    "Table_浮板绑码": [{
                        "SN": "ABC00001D",
                        "SN_Floor_L": "1" * 17 + "A",
                        "SN_Floor_R": "2" * 17 + "B",
                    }],
                }

            def fetch_latest_by_sn(self, table, sn_field, sn_value, fields):
                for row in self.tables.get(table, []):
                    if str(row.get(sn_field, "")) == str(sn_value):
                        return {f: row.get(f, "") for f in fields}
                return None
        return Client()

    def test_convert_bracket(self):
        res = run_multi_code(self._client(), ["ABC00001D"], ["Bracket_SN", "CS_SN", "SN48"])
        self.assertEqual(res["headers"], ["输入码", "48位SN", "Bracket_SN", "CS_SN"])
        self.assertEqual(res["rows"][0], ["ABC00001D", "M" * 48, "ABC00001D", "ABC000017"])
        self.assertEqual(res["errors"], [])

    def test_convert_cs(self):
        res = run_multi_code(self._client(), ["ABC000017"], ["Bracket_SN", "CS_SN", "SN48"])
        self.assertEqual(res["rows"][0], ["ABC000017", "M" * 48, "ABC00001D", "ABC000017"])

    def test_convert_sn48(self):
        res = run_multi_code(self._client(), ["M" * 48], ["Bracket_SN", "CS_SN", "SN48"])
        self.assertEqual(res["rows"][0], ["M" * 48, "M" * 48, "ABC00001D", "ABC000017"])

    def test_convert_bad(self):
        res = run_multi_code(self._client(), ["BADCODE"], ["Bracket_SN", "CS_SN", "SN48"])
        self.assertEqual(len(res["errors"]), 1)

    def test_forced_type(self):
        res = run_multi_code(self._client(), ["ABC00001D"], ["Bracket_SN", "CS_SN", "SN48"],
                             forced_type="Bracket_SN")
        self.assertEqual(res["rows"][0][1], "M" * 48)
        self.assertEqual(res["rows"][0][2], "ABC00001D")
        self.assertEqual(res["rows"][0][3], "ABC000017")

    def test_column_order_and_names(self):
        all_cats = [k for k, _ in CATEGORY_LABELS]
        res = run_multi_code(self._client(), ["ABC00001D"], all_cats)
        self.assertEqual(res["headers"], [
            "输入码", "48位SN", "Bracket_SN", "CS_SN", "SNB", "SNC",
            "Bracket_MD_S_C2177P602__Sn", "Bracket_TB_S_C2177P603__Sn", "Bracket_TB_N_C2177P605__Sn",
            "Swing_Arm_C2177P614-2__Sn", "Arm_Base_C2177P606-2__Sn", "Swing_Arm_Mirror_C2177P615-2__Sn",
            "Swing_Arm_Mirror_C2177P615-1__Sn", "Arm_Base_C2177P606-1__Sn", "Swing_Arm_C2177P614-1__Sn",
            "SN_Floor_L", "SN_Floor_R",
        ])
        row = res["rows"][0]
        self.assertEqual(row[1], "M" * 48)
        self.assertEqual(row[2], "ABC00001D")
        self.assertEqual(row[3], "ABC000017")
        self.assertEqual(row[4], "ABC00001M")
        self.assertEqual(row[5], "ABC00002M")
        self.assertEqual(row[6], "ABC00001E")
        self.assertEqual(row[7], "ABC00001C")
        self.assertEqual(row[8], "ABC00001B")
        self.assertEqual(row[9], "ABC00002H")
        self.assertEqual(row[10], "ABC000029")
        self.assertEqual(row[11], "ABC00002I")
        self.assertEqual(row[12], "ABC00001I")
        self.assertEqual(row[13], "ABC000019")
        self.assertEqual(row[14], "ABC00001H")
        self.assertEqual(row[15], "1" * 17 + "A")
        self.assertEqual(row[16], "2" * 17 + "B")

    def test_no_input_code(self):
        res = run_multi_code(self._client(), ["ABC00001D"], ["Bracket_SN", "CS_SN"],
                             include_input_code=False)
        self.assertEqual(res["headers"], ["Bracket_SN", "CS_SN"])
        self.assertEqual(res["rows"][0], ["ABC00001D", "ABC000017"])

    def test_input_equals_selected(self):
        res = run_multi_code(self._client(), ["ABC000017"], ["CS_SN", "Bracket_SN"])
        self.assertEqual(res["headers"], ["输入码", "Bracket_SN", "CS_SN"])
        self.assertEqual(res["rows"][0], ["ABC000017", "ABC00001D", "ABC000017"])

    def test_swing_arm_not_swapped(self):
        res = run_multi_code(self._client(), ["ABC00002H"],
                             ["Swing_Arm_C2177P614", "CS_SN"])
        self.assertEqual(res["headers"],
                         ["输入码", "CS_SN", "Swing_Arm_C2177P614-2__Sn", "Swing_Arm_C2177P614-1__Sn"])
        row = res["rows"][0]
        self.assertEqual(row[1], "ABC000017")
        self.assertEqual(row[2], "ABC00002H")
        self.assertEqual(row[3], "ABC00001H")


class TestTimeQueryFilter(unittest.TestCase):
    def test_passes_datetime_not_float(self):
        """回归测试：时间范围查询必须传 datetime 参数，不能传 float 序列号
        （否则会因隐式类型转换导致 +2 天偏移）。"""
        import datetime as dt
        reg = get_registry()
        recorded = {}

        class Client:
            def fetch_by_time(self, table, fields, start, end, sn_filter, limit,
                              on_rows=None):
                recorded["start"] = start
                recorded["end"] = end
                return []

        run_time_query(Client(), reg, ["Table_异音测试"],
                       dt.datetime(2026, 12, 6, 13, 0, 0),
                       dt.datetime(2026, 12, 7, 13, 0, 0), None)
        self.assertIsInstance(recorded["start"], dt.datetime)
        self.assertIsInstance(recorded["end"], dt.datetime)


class TestTimeQueryProgress(unittest.TestCase):
    def _client(self):
        class Client:
            def fetch_by_time(self, table, fields, start, end, sn_filter, limit,
                              on_rows=None):
                return [{"SN": "A", "TestTime": "2026-01-01 10:00:00", "Result": "OK"}]
        return Client()

    def test_progress_is_table_count(self):
        reg = get_registry()
        calls = []

        def prog(cur, total, msg):
            calls.append((cur, total))

        run_time_query(self._client(), reg, ["Table_异音测试", "Table_平面度"],
                       None, None, None, progress=prog)
        self.assertEqual(calls[-1], (2, 2))  # 2 张表全部完成
        self.assertIn((0, 2), calls)          # 第一张表开始
        self.assertIn((1, 2), calls)          # 第一张表完成

    def test_on_table_done_per_table(self):
        reg = get_registry()
        saved = []

        run_time_query(self._client(), reg, ["Table_异音测试", "Table_平面度"],
                       None, None, None,
                       on_table_done=lambda t: saved.append(t["name"]))
        self.assertEqual(saved, ["Table_异音测试", "Table_平面度"])

    def test_on_table_done_failure_does_not_break(self):
        reg = get_registry()

        def boom(_t):
            raise OSError("disk full")

        res = run_time_query(self._client(), reg, ["Table_异音测试"],
                             None, None, None, on_table_done=boom)
        # 保存失败只记录错误，查询结果仍然返回
        self.assertEqual(len(res["tables"]), 1)
        self.assertTrue(any("保存失败" in e["error"] for e in res["errors"]))


class TestReadTableFile(unittest.TestCase):
    def _write_csv(self, rows):
        import csv as csv_mod
        import os
        import tempfile
        p = os.path.join(tempfile.mkdtemp(), "t.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv_mod.writer(f)
            for r in rows:
                w.writerow(r)
        return p

    def test_no_header_keeps_first_row(self):
        aliases = {"Bracket_SN": ["Bracket_SN"], "CS_SN": ["CS_SN"], "SN48": ["明码"]}
        p = self._write_csv([["ABC00001D"], ["ABC000017"], ["ABC00002D"]])
        headers, rows = read_table_file(p, aliases)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], ["ABC00001D"])  # 第一行不被跳过

    def test_with_header_skips_first_row(self):
        aliases = {"Bracket_SN": ["Bracket_SN"], "CS_SN": ["CS_SN"], "SN48": ["明码"]}
        p = self._write_csv([["Bracket_SN"], ["ABC00001D"], ["ABC00002D"]])
        headers, rows = read_table_file(p, aliases)
        self.assertEqual(headers, ["Bracket_SN"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], ["ABC00001D"])

    def test_header_ming_code(self):
        aliases = {"SN48": ["明码"]}
        p = self._write_csv([["明码"], ["M" * 48]])
        headers, rows = read_table_file(p, aliases)
        self.assertEqual(headers, ["明码"])
        self.assertEqual(len(rows), 1)


class TestCustomQuery(unittest.TestCase):
    def test_detect_input_column(self):
        fields = ["SN", "CS中支撑_Sn", "明码"]
        self.assertEqual(detect_input_column(["序号", "SN"], fields), (1, "SN"))
        self.assertEqual(detect_input_column(["明码"], fields), (0, "明码"))
        self.assertEqual(detect_input_column(["其他"], fields), (0, None))

    def test_find_column_by_header(self):
        headers = ["SN", "Swing_Arm_C2177P614-2__Sn", "TestTime"]
        self.assertEqual(find_column_by_header(headers, "Swing_Arm_C2177P614-2__Sn"), 1)
        self.assertEqual(find_column_by_header(headers, "sn"), 0)
        self.assertIsNone(find_column_by_header(headers, "不存在"))

    def _client(self, indexed=False):
        class Client:
            def __init__(self):
                self.rows = [
                    {"SN": "A", "值": 1, "TestTime": "2026-01-01 10:00:00"},
                    {"SN": "A", "值": 2, "TestTime": "2026-01-02 10:00:00"},
                    {"SN": "B", "值": 3, "TestTime": "2026-01-03 10:00:00"},
                ]

            def execute(self, sql, params=None):
                # 索引检测：indexed=True 时返回字段“SN”有索引
                return [{"name": "SN"}] if indexed else []

            def fetch_by_field_in(self, table, field, values, fields,
                                  cancel_event=None):
                value_set = {str(v) for v in values}
                matches = [r for r in self.rows if str(r.get(field, "")) in value_set]
                return [{f: r.get(f, "") for f in fields} for r in matches]

            def fetch_all_columns(self, table, fields, on_rows=None,
                                  cancel_event=None):
                return [{f: r.get(f, "") for f in fields} for r in self.rows]
        return Client()

    def test_keep_latest(self):
        res = run_custom_query(self._client(), "T", "SN", ["值"], ["A", "B"], keep_latest=True)
        self.assertEqual(res["headers"], ["SN", "值"])
        self.assertEqual(res["rows"], [["A", 2], ["B", 3]])

    def test_all(self):
        res = run_custom_query(self._client(), "T", "SN", ["值"], ["A", "B"], keep_latest=False)
        self.assertEqual(res["rows"], [["A", 1], ["A", 2], ["B", 3]])

    def test_not_found(self):
        res = run_custom_query(self._client(), "T", "SN", ["值"], ["C"], keep_latest=True)
        self.assertEqual(res["rows"], [["C", ""]])

    def test_indexed_batched(self):
        # 有索引字段走分批 IN 路径，结果应与无索引一致
        res = run_custom_query(self._client(indexed=True), "T", "SN", ["值"], ["A", "B"],
                               keep_latest=True)
        self.assertEqual(res["rows"], [["A", 2], ["B", 3]])

    def test_cancel_propagates(self):
        class Client:
            def execute(self, sql, params=None):
                return []

            def fetch_all_columns(self, table, fields, on_rows=None, cancel_event=None):
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError("查询已取消")
                return []

        ev = threading.Event()
        ev.set()
        with self.assertRaises(CancelledError):
            run_custom_query(Client(), "T", "SN", ["值"], ["A"], keep_latest=True,
                             cancel_event=ev)

    def test_datetime_formatted(self):
        # TestTime 为 datetime 时应被格式化成字符串
        import datetime as dt

        class Client:
            def execute(self, sql, params=None):
                return []

            def fetch_all_columns(self, table, fields, on_rows=None, cancel_event=None):
                return [{"SN": "A", "值": 9, "TestTime": dt.datetime(2026, 3, 4, 5, 6, 7)}]

        res = run_custom_query(Client(), "T", "SN", ["值", "TestTime"], ["A"],
                               keep_latest=True)
        self.assertEqual(res["rows"], [["A", 9, "2026-03-04 05:06:07"]])


class TestMultiTable(unittest.TestCase):
    def _registry(self):
        class Reg:
            def __init__(self):
                self.tables = {
                    "T1": {"name": "T1",
                           "fields": ["SN", "TestTime", "Result", "业务A", "TestData"],
                           "business_fields": ["业务A"]},
                    "T2": {"name": "T2",
                           "fields": ["SN", "TestTime", "Result", "业务B"],
                           "business_fields": ["业务B"]},
                    "T3": {"name": "T3",
                           "fields": ["SN", "明码", "TestTime", "Result"],
                           "business_fields": []},
                }

            def get_table(self, name):
                return self.tables.get(name)

            def useful_fields(self, table, include_all=False):
                if include_all:
                    return [f for f in table["fields"] if f not in ("TestData", "JsonData")]
                fields = [f for f in ("SN", "TestTime", "Result") if f in table["fields"]]
                fields += [f for f in table["business_fields"] if f not in fields]
                return [f for f in fields if f not in ("TestData", "JsonData")]
        return Reg()

    def _client(self):
        class Client:
            def __init__(self):
                self.rows = {
                    "T1": [
                        {"SN": "A1D", "TestTime": "2026-01-01 10:00:00", "Result": "OK1", "业务A": "x"},
                        {"SN": "A1D", "TestTime": "2026-01-02 10:00:00", "Result": "OK1v2", "业务A": "x2"},
                        {"SN": "B1D", "TestTime": "2026-01-03 10:00:00", "Result": "OK2", "业务A": "y"},
                    ],
                    "T3": [
                        {"SN": "S1D", "明码": "M" * 48, "TestTime": "2026-01-01 10:00:00", "Result": "OK"},
                    ],
                }

            def fetch_by_field_in(self, table, field, values, fields, cancel_event=None):
                value_set = {str(v) for v in values}
                matches = [r for r in self.rows.get(table, []) if str(r.get(field, "")) in value_set]
                return [{f: r.get(f, "") for f in fields} for r in matches]
        return Client()

    def test_bracket_sn_all(self):
        res = run_multi_table_query(self._client(), self._registry(), ["T1", "T2"],
                                    ["A1D", "B1D"], include_all=False, keep_latest=False)
        self.assertEqual(res["match_field"], "SN")
        t1 = res["tables"][0]
        self.assertEqual(t1["name"], "T1")
        # headers = SN + 有用字段(TestTime/Result/业务A)
        self.assertEqual(t1["headers"], ["SN", "TestTime", "Result", "业务A"])
        # A1D 有两条（全部返回），B1D 一条
        self.assertEqual([r[0] for r in t1["rows"]], ["A1D", "A1D", "B1D"])

    def test_bracket_sn_keep_latest(self):
        res = run_multi_table_query(self._client(), self._registry(), ["T1"],
                                    ["A1D", "B1D"], include_all=False, keep_latest=True)
        t1 = res["tables"][0]
        # A1D 取最新（Result=OK1v2），B1D 一条
        self.assertEqual(t1["rows"], [["A1D", "2026-01-02 10:00:00", "OK1v2", "x2"],
                                      ["B1D", "2026-01-03 10:00:00", "OK2", "y"]])

    def test_not_found_empty_row(self):
        res = run_multi_table_query(self._client(), self._registry(), ["T1"],
                                    ["C1D"], include_all=False, keep_latest=False)
        t1 = res["tables"][0]
        self.assertEqual(t1["rows"], [["C1D", "", "", ""]])

    def test_always_matches_sn(self):
        # 统一匹配 SN 字段：48位码也只按 SN 匹配，查不到则输出空行
        res = run_multi_table_query(self._client(), self._registry(), ["T1"],
                                    ["M" * 48], include_all=False, keep_latest=False)
        self.assertEqual(res["match_field"], "SN")
        t1 = res["tables"][0]
        self.assertEqual(t1["headers"], ["SN", "TestTime", "Result", "业务A"])
        self.assertEqual(t1["rows"], [["M" * 48, "", "", ""]])

    def test_datetime_formatted(self):
        # TestTime 为 datetime 时应被格式化成字符串（避免导出成 4XXXX.xxx）
        import datetime as dt

        class Client:
            def fetch_by_field_in(self, table, field, values, fields, cancel_event=None):
                return [{"SN": "A1D", "TestTime": dt.datetime(2026, 1, 2, 10, 30, 0),
                         "Result": "OK", "业务A": "x"}]

        res = run_multi_table_query(Client(), self._registry(), ["T1"], ["A1D"],
                                    include_all=False, keep_latest=False)
        t1 = res["tables"][0]
        self.assertEqual(t1["rows"][0], ["A1D", "2026-01-02 10:30:00", "OK", "x"])

    def test_progress_counts_sn_batches_per_table_and_preserves_result_rows(self):
        updates = []
        codes = ["A1D", "X1D", "B1D", "A1D"]
        with patch("core.multi_table.BATCH_SIZE", 1), patch(
            "core.multi_table.PROGRESS_INTERVAL", 0
        ):
            result = run_multi_table_query(
                self._client(), self._registry(), ["T1", "T2"], codes,
                progress=lambda current, total, message: updates.append((current, total, message)),
            )

        queries = [(current, total, msg.split(" · ")[0])
                   for current, total, msg in updates if "已查不同 SN" in msg]
        self.assertEqual(queries, [
            (i, 3, f"第 {table_index}/2 张表 {table}")
            for table_index, table in enumerate(("T1", "T2"), 1)
            for i in range(4)
        ])
        self.assertEqual([row[0] for row in result["tables"][0]["rows"]],
                         ["A1D", "A1D", "X1D", "B1D", "A1D", "A1D"])
        self.assertEqual([row[0] for row in result["tables"][1]["rows"]], codes)
        self.assertEqual(result["queried_count"], 6)
        self.assertEqual(updates[-1][:2], (4, 4))

    def test_progress_throttles_fast_batches_but_keeps_stage_boundaries(self):
        updates = []
        with patch("core.multi_table.BATCH_SIZE", 1), patch(
            "core.multi_table.monotonic", return_value=1.0
        ):
            run_multi_table_query(
                self._client(), self._registry(), ["T1"], ["A1D", "B1D", "X1D"],
                progress=lambda current, total, message: updates.append((current, total)),
            )
        self.assertEqual(updates, [(0, 3), (3, 3), (0, 3), (3, 3)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
