"""覆盖导入、导出和查询的数据完整性回归。"""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import openpyxl

from core import exporter
from core.custom_query import run_custom_query
from core.import_sn import read_table_file
from core.multi_code import detect_code_type_by_value
from core.multi_table import run_multi_table_query
from core.registry import get_registry
from db.connection import CancelledError, DbClient, DbError


class TestImportRegressions(TestCase):
    def test_headerless_csv_keeps_first_row_for_every_supported_category(self):
        codes = [f"00000001{suffix}" for suffix in "D7MECBH9I"]
        codes += ["0" * 17 + "A", "0" * 48]
        with TemporaryDirectory() as d:
            path = Path(d) / "codes.csv"
            for code in codes:
                with self.subTest(category=detect_code_type_by_value(code)):
                    path.write_text(f"\n{code}\n{code}\n", encoding="utf-8")
                    self.assertEqual(read_table_file(path), (["列1"], [[code], [code]]))

    def test_headerless_xlsx_preserves_text_codes(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "codes.xlsx"
            exporter.save_xlsx(path, [("码", [], [["00000001M"], ["00000002M"]])])
            self.assertEqual(read_table_file(path), (["列1"], [["00000001M"], ["00000002M"]]))


class TestExportRegressions(TestCase):
    def test_xlsx_splits_large_sheet_and_preserves_other_sheet_names(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "out.xlsx"
            with patch.object(exporter, "XLSX_MAX_DATA_ROWS", 2):
                exporter.save_xlsx(path, [
                    ("数据", ["SN"], [["001"], ["=1+1"], ["003"]]),
                    ("数据(2)", ["SN"], [["004"]]),
                ])
            workbook = openpyxl.load_workbook(path, data_only=False)
            try:
                self.assertEqual(workbook.sheetnames, ["数据", "数据(3)", "数据(2)"])
                self.assertEqual(list(workbook["数据"].values), [("SN",), ("001",), ("=1+1",)])
                self.assertEqual(workbook["数据"]["A3"].data_type, "s")
                self.assertEqual(list(workbook["数据(3)"].values), [("SN",), ("003",)])
                self.assertEqual(workbook["数据(3)"].freeze_panes, "A2")
                self.assertEqual(workbook["数据(3)"].auto_filter.ref, "A1:A2")
                self.assertEqual(list(workbook["数据(2)"].values), [("SN",), ("004",)])
            finally:
                workbook.close()

    def test_xlsx_oversize_cell_reports_failure_without_overwriting(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "out.xlsx"
            exporter.save_xlsx(path, [("数据", ["SN"], [["001"]])])
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "超出 Excel 限制"):
                exporter.save_xlsx(path, [("数据", ["SN"], [["x" * 32768]])])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(d).iterdir()), [path])


class TestQueryRegressions(TestCase):
    TABLE = "Table_异音测试"

    def _client(self, rows, indexed=True):
        client = Mock(spec=DbClient)
        client.iter_code_match_batches = None
        client.execute.return_value = [{"name": "SN"}] if indexed else []
        client.fetch_all_columns.return_value = rows
        client.count_rows_estimate.return_value = len(rows)

        def fetch_batch(_table, field, values, _fields, **_kwargs):
            return [row for row in rows if row[field] in values]

        client.fetch_by_field_in.side_effect = fetch_batch
        return client

    def test_duplicate_lookup_codes_across_batches_do_not_multiply_matches(self):
        client = self._client([
            {"SN": "A", "Result": "1"},
            {"SN": "A", "Result": "2"},
            {"SN": "B", "Result": "3"},
        ])
        codes = ["A", "B", "A"]
        expected = ["1", "2", "3", "1", "2"]
        with patch("core.multi_table.BATCH_SIZE", 1), patch("core.custom_query.BATCH_SIZE", 1):
            multi = run_multi_table_query(client, get_registry(), [self.TABLE], codes)
            custom = run_custom_query(client, self.TABLE, "SN", ["Result"], codes,
                                      keep_latest=False)
        self.assertEqual([row[2] for row in multi["tables"][0]["rows"]], expected)
        self.assertEqual([row[1] for row in custom["rows"]], expected)

    def test_keep_latest_handles_null_time_with_a_valid_time(self):
        rows = [
            {"SN": "A", "Result": "旧", "TestTime": None},
            {"SN": "A", "Result": "新", "TestTime": datetime(2026, 12, 14, 8)},
        ]
        multi = run_multi_table_query(
            self._client(rows), get_registry(), [self.TABLE], ["A"], keep_latest=True)
        self.assertEqual(multi["tables"][0]["rows"][0][:3], ["A", "2026-12-14 08:00:00", "新"])
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                custom = run_custom_query(
                    self._client(rows, indexed), self.TABLE, "SN", ["Result"], ["A"])
                self.assertEqual(custom["rows"], [["A", "新"]])

    def test_custom_scan_reports_read_counts_when_total_is_unknown(self):
        client = self._client([], indexed=False)
        client.count_rows_estimate.return_value = 0

        def fetch(table, fields, on_rows, cancel_event):
            on_rows(10_000)
            on_rows(20_000)
            return []

        client.fetch_all_columns.side_effect = fetch
        progress = Mock()
        with patch("core.custom_query.monotonic", side_effect=[0.0, 0.1, 1.1]):
            run_custom_query(client, self.TABLE, "SN", ["Result"], ["A"], progress=progress)
        texts = [call.args[2] for call in progress.call_args_list]
        self.assertFalse(any("10,000" in text for text in texts))
        self.assertTrue(any("20,000" in text for text in texts))

    def test_null_lookup_value_does_not_match_literal_none(self):
        client = self._client([{"SN": None, "Result": "误匹配"}], indexed=False)
        result = run_custom_query(client, self.TABLE, "SN", ["Result"], ["None"],
                                  keep_latest=False)
        self.assertEqual(result["rows"], [["None", ""]])

    def test_custom_query_can_cancel_after_database_read(self):
        event = Event()
        client = self._client([], indexed=False)

        def fetch_rows(*_args, **_kwargs):
            event.set()
            return [{"SN": "A", "Result": "OK"}]

        client.fetch_all_columns.side_effect = fetch_rows
        with self.assertRaises(CancelledError):
            run_custom_query(client, self.TABLE, "SN", ["Result"], ["A"], cancel_event=event)


class TestConnectionRegressions(TestCase):
    def test_connect_applies_separate_query_timeout(self):
        connection = Mock()
        driver = Mock()
        driver.connect.return_value = connection
        client = DbClient({"connect_timeout": 17}, query_timeout=42)
        with patch("db.connection._import_pyodbc", return_value=driver):
            client.connect()
            client.connect()
        driver.connect.assert_called_once()
        self.assertEqual(driver.connect.call_args.kwargs["timeout"], 17)
        self.assertEqual(connection.timeout, 42)
        client.close()
        connection.close.assert_called_once()

    def test_fetch_errors_are_reported_as_db_errors_and_close_cursor(self):
        cursor = Mock(description=[("SN",)])
        cursor.fetchmany.side_effect = RuntimeError("读取失败")
        client = DbClient({})
        client._conn = Mock()
        client._conn.cursor.return_value = cursor
        with self.assertRaisesRegex(DbError, "读取失败"):
            client.execute("SELECT [SN] FROM [T]")
        cursor.close.assert_called_once()

    def test_cancelled_before_execute_does_not_connect(self):
        event = Event()
        event.set()
        with patch("db.connection._import_pyodbc") as import_driver:
            with self.assertRaises(CancelledError):
                DbClient({}).execute("SELECT 1", cancel_event=event)
        import_driver.assert_not_called()
