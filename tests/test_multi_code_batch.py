"""跨表批量转换和 SQL Server 查询策略的回归测试。"""
import json
from collections import Counter
from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock, patch

from core.multi_code import (
    BRACKET_TABLE, CA_CS_TABLE, CATEGORY_LABELS, CS_MODULE_TABLE,
    CUODONG_TABLE, FUBAN_TABLE, run_multi_code,
)
from db.connection import DbClient, DbError


class TestBatchQueries(TestCase):
    def test_find_all_indexed_binds_characters_as_column_type(self):
        client = DbClient({})
        matches = [{"SN": "A"}, {"SN": "A"}]
        client.execute = Mock(side_effect=[
            [{"indexed": 1, "data_type": "varchar", "collation_name": "Chinese_PRC_CI_AS",
              "compatibility_level": 150}],
            matches,
            [],
        ])
        batches = list(client.iter_code_match_batches("T", "SN", ["A", "B", "铝"], ["SN"], 2))
        self.assertEqual([item[:3] for item in batches],
                         [(["A", "B"], matches, "参数批查"), (["铝"], [], "参数批查")])
        first_query, first_values = client.execute.call_args_list[1].args
        last_query, last_values = client.execute.call_args_list[2].args
        self.assertIn("CONVERT(varchar(128), ?) COLLATE Chinese_PRC_CI_AS", first_query)
        self.assertIn("CONVERT(nvarchar(128), ?)", last_query)
        self.assertEqual(first_values, ["A", "B"])
        self.assertEqual(last_values, ["铝"])

    def test_find_all_unindexed_uses_bounded_json_batches_and_preserves_duplicates(self):
        client = DbClient({})
        matches = [{"SN": "B", "Value": 1}, {"SN": "B", "Value": 2}]
        client.execute = Mock(side_effect=[
            [{"indexed": 0, "data_type": "varchar", "collation_name": "Chinese_PRC_CI_AS",
              "compatibility_level": 150}],
            matches,
            [],
        ])
        with patch("db.connection.MULTI_TABLE_SCAN_BATCH_SIZE", 3):
            batches = list(client.iter_code_match_batches("T", "SN", ["A", "B", "C", "D"],
                                                          ["SN", "Value"], 2))
        self.assertEqual([item[:3] for item in batches],
                         [(["A", "B", "C"], matches, "JSON 集合查找"), (["D"], [], "JSON 集合查找")])
        for call, keys in zip(client.execute.call_args_list[1:], (["A", "B", "C"], ["D"])):
            sql, params = call.args
            self.assertIn("[SN] IN (SELECT", sql)
            self.assertIn("OPENJSON", sql)
            self.assertEqual(len(params), 1)
            self.assertEqual(json.loads(params[0]), keys)

    def test_indexed_batches_keep_input_ordinals_and_isolate_batch_failure(self):
        client = DbClient({})
        client.execute = Mock(side_effect=[
            [{"indexed": 1, "data_type": "varchar", "collation_name": "Chinese_PRC_CI_AS",
              "compatibility_level": 150}],
            [{"_lookup_ordinal": 1, "SN": "D2"}, {"_lookup_ordinal": 0, "SN": "D1"}],
            DbError("查询超时\n语句：SELECT ..."),
            [{"_lookup_ordinal": 0, "SN": "D5"}],
        ])
        with patch("db.connection.CODE_LOOKUP_BATCH_SIZE", 2):
            found, errors = client.fetch_latest_code_rows(
                CUODONG_TABLE, "明码", ["a", "A", "b", "c", "d", "a"], ["SN"])
        self.assertEqual(found, {"A": {"SN": "D2"}, "a": {"SN": "D1"}, "d": {"SN": "D5"}})
        self.assertEqual(set(errors), {"b", "c"})
        self.assertIn("查询超时", errors["b"])
        self.assertNotIn("SELECT", errors["b"])
        sql, params = client.execute.call_args_list[1].args
        self.assertEqual(params, ["a", "A"])
        self.assertIn("CROSS APPLY (SELECT TOP (1)", sql)
        self.assertIn("CONVERT(varchar(128), ?)", sql)
        self.assertIn("COLLATE Chinese_PRC_CI_AS", sql)
        self.assertIn("ORDER BY t.[TestTime] DESC", sql)

    def test_modern_unindexed_batch_uses_one_json_parameter_per_scan(self):
        client = DbClient({})
        client.execute = Mock(side_effect=[
            [{"indexed": 0, "data_type": "nvarchar", "collation_name": "Chinese_PRC_CI_AS",
              "compatibility_level": 130}],
            [{"_lookup_ordinal": 2, "SN": "D3"}],
            [{"_lookup_ordinal": 1, "SN": "D5"}],
        ])
        with patch("db.connection.CODE_LOOKUP_BATCH_SIZE", 2), patch(
            "db.connection.CODE_LOOKUP_SCAN_BATCH_SIZE", 3
        ):
            keys = ["一", "二", "三", "四", "五"]
            found, errors = client.fetch_latest_code_rows(CUODONG_TABLE, "明码", keys, ["SN"])
        self.assertEqual(found, {"三": {"SN": "D3"}, "五": {"SN": "D5"}})
        self.assertFalse(errors)
        for call, expected in zip(client.execute.call_args_list[1:], (keys[:3], keys[3:])):
            sql, params = call.args
            self.assertIn("OPENJSON", sql)
            self.assertIn("INNER HASH JOIN", sql)
            self.assertIn("PARTITION BY k.[ordinal] ORDER BY t.[TestTime] DESC", sql)
            self.assertEqual(sql.count("?"), 1)
            self.assertEqual(json.loads(params[0]), expected)

    def test_legacy_server_keeps_parameterized_set_queries(self):
        client = DbClient({})
        client.execute = Mock(side_effect=[
            [{"indexed": 0, "data_type": "varchar", "collation_name": "Chinese_PRC_CI_AS",
              "compatibility_level": 120}],
            [],
            [],
        ])
        with patch("db.connection.CODE_LOOKUP_BATCH_SIZE", 2):
            client.fetch_latest_code_rows(CUODONG_TABLE, "明码", ["A", "铝", "B", "C"], ["SN"])
        first_sql, first_params = client.execute.call_args_list[1].args
        self.assertEqual(first_params, ["A", "铝"])
        self.assertIn("INNER HASH JOIN", first_sql)
        self.assertIn("CONVERT(nvarchar(128), ?)", first_sql)
        self.assertNotIn("OPENJSON", first_sql)


class _LookupFixture:
    bracket = "ABCDE001D"
    cs = "ABCDE0017"
    left = "ABCDE001M"
    right = "ABCDE002M"
    serial = "A" * 48
    second_serial = "B" * 48
    part = "ABCDE001E"

    def __init__(self):
        old, new = datetime(2026, 1, 1), datetime(2026, 1, 2)
        self.data = {
            CUODONG_TABLE: [
                {"SN": self.bracket, "明码": self.serial, "TestTime": old},
                {"SN": self.bracket, "明码": self.second_serial, "TestTime": new},
            ],
            BRACKET_TABLE: [
                {"SN": self.bracket, "CS中支撑_Sn": self.cs, "TestTime": new,
                 "Bracket_MD_S_C2177P602__Sn": self.part},
            ],
            CA_CS_TABLE: [
                {"SN": self.cs, "SNB": self.left, "SNC": self.right, "TestTime": old},
                {"SN": "ABCDE0027", "SNC": self.left, "TestTime": new},
            ],
            CS_MODULE_TABLE: [
                {"SN": self.cs, "Swing_Arm_C2177P614-2__Sn": "ABCDE001H",
                 "Swing_Arm_C2177P614-1__Sn": "ABCDE002H", "TestTime": new},
            ],
            FUBAN_TABLE: [{"SN": self.bracket, "SN_Floor_R": "0" * 17 + "B", "TestTime": new}],
        }
        self.calls = []

    def fetch_latest_code_rows(self, table, field, keys, fields):
        keys = list(dict.fromkeys(keys))
        self.calls.append((table, field, keys, fields))
        hits = {}
        for key in keys:
            matching = [row for row in self.data[table] if row.get(field) == key]
            if matching:
                row = max(matching, key=lambda value: value["TestTime"])
                hits[key] = {name: row.get(name) for name in fields}
        return hits, {}


class TestBatchConversion(TestCase):
    def test_48_to_bracket_skips_unneeded_bridge_and_preserves_duplicates(self):
        client = _LookupFixture()
        result = run_multi_code(client, [client.serial, client.serial], ["Bracket_SN"])
        self.assertEqual(result["rows"], [[client.serial, client.bracket]] * 2)
        self.assertEqual(client.calls, [(CUODONG_TABLE, "明码", [client.serial], ["SN"])])

    def test_48_to_all_reuses_forward_bridge_and_preserves_original_48(self):
        client = _LookupFixture()
        result = run_multi_code(client, [client.serial, client.second_serial],
                                [category for category, _ in CATEGORY_LABELS])
        self.assertTrue(all(len(row) == len(result["headers"]) for row in result["rows"]))
        first, second = [dict(zip(result["headers"], row)) for row in result["rows"]]
        self.assertEqual(first["48位SN"], client.serial)
        self.assertEqual(second["48位SN"], client.second_serial)
        self.assertEqual(first["CS_SN"], client.cs)
        self.assertEqual(first["Bracket_MD_S_C2177P602__Sn"], client.part)
        self.assertEqual(first["Swing_Arm_C2177P614-1__Sn"], "ABCDE002H")
        self.assertEqual(first["SN_Floor_R"], "0" * 17 + "B")
        counts = Counter((table, field) for table, field, _, _ in client.calls)
        self.assertEqual(len(client.calls), 5)
        self.assertEqual(counts[(BRACKET_TABLE, "SN")], 1)
        bracket_call = next(call for call in client.calls if call[:2] == (BRACKET_TABLE, "SN"))
        self.assertIn("CS中支撑_Sn", bracket_call[3])

    def test_priority_between_snb_and_snc_and_error_order_across_chunks(self):
        client = _LookupFixture()
        progress = Mock()
        codes = [client.right, "?", client.left, "C" * 48, client.right]
        with patch("core.multi_code.CODE_LOOKUP_SCAN_BATCH_SIZE", 3):
            result = run_multi_code(client, codes, ["Bracket_SN", "CS_SN", "Slider_SN"],
                                    progress=progress)
        self.assertEqual(result["rows"], [
            [client.right, client.bracket, client.cs, client.left, client.right],
            ["?", "", "", "", ""],
            [client.left, client.bracket, client.cs, client.left, client.right],
            ["C" * 48, "", "", "", ""],
            [client.right, client.bracket, client.cs, client.left, client.right],
        ])
        self.assertEqual([error["code"] for error in result["errors"]], ["?", "C" * 48])
        self.assertTrue(any(call[2] == [client.right] for call in client.calls
                            if call[:2] == (CA_CS_TABLE, "SNC")))
        self.assertEqual(progress.call_args.args[:2], (len(codes), len(codes)))
