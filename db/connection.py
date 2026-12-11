# -*- coding: utf-8 -*-
"""SQL Server 连接层（基于 pyodbc，懒加载）。

pyodbc 在 import 本模块时不做顶层导入，而是在真正连接时导入，
这样即使机器上没装 pyodbc，程序也能启动并在连接时报出友好错误。
"""
from __future__ import annotations

from typing import Any


class DbError(Exception):
    """数据库错误（连接失败、驱动缺失、SQL 失败等）。"""


class CancelledError(DbError):
    """用户主动取消查询（区别于真正的数据库错误）。"""


def quote_ident(name: str) -> str:
    """把字段名/表名包成 SQL Server 的方括号标识符，转义内部右括号。"""
    return "[" + str(name).replace("]", "]]") + "]"


def build_connection_string(conn: dict, mask_password: bool = False) -> str:
    parts = []
    driver = (conn.get("driver") or "").strip()
    if driver:
        parts.append(f"DRIVER={{{driver}}}")
    server = (conn.get("server") or "").strip()
    port = conn.get("port")
    if server:
        if port:
            parts.append(f"SERVER={server},{port}")
        else:
            parts.append(f"SERVER={server}")
    database = (conn.get("database") or "").strip()
    if database:
        parts.append(f"DATABASE={database}")
    if conn.get("trusted_connection"):
        parts.append("Trusted_Connection=yes")
    else:
        parts.append(f"UID={conn.get('username', '') or ''}")
        pwd = conn.get("password", "") or ""
        parts.append(f"PWD={'***' if (mask_password and pwd) else pwd}")
    # 旧版 "SQL Server" 驱动不支持 Encrypt / TrustServerCertificate 关键字，需跳过，
    # 否则会报 “无效的连接字符串属性”。
    legacy_driver = driver.strip().lower() == "sql server"
    if not legacy_driver:
        if conn.get("trust_server_certificate"):
            parts.append("TrustServerCertificate=yes")
        parts.append(f"Encrypt={'yes' if conn.get('encrypt') else 'no'}")
    return ";".join(parts)


def list_odbc_drivers() -> list[str]:
    """返回本机已安装的 ODBC 驱动名列表（供设置对话框检测）。"""
    pyodbc = _import_pyodbc()
    try:
        return [d for d in pyodbc.drivers() if d]
    except Exception:  # noqa: BLE001
        return []


def _import_pyodbc():
    try:
        import pyodbc  # noqa: PLC0415 - 懒加载
    except ImportError as exc:
        raise DbError(
            "未安装 pyodbc，无法连接数据库。\n"
            "请执行：pip install pyodbc\n"
            "并确认服务器已安装“ODBC Driver 17/18 for SQL Server”。"
        ) from exc
    return pyodbc


class DbClient:
    """轻量 SQL Server 客户端，返回 dict 形式的行。"""

    def __init__(self, conn_cfg: dict, query_timeout: int = 600):
        self._conn_cfg = conn_cfg
        self._query_timeout = query_timeout
        self._conn = None
        self._pyodbc = None

    def connect(self) -> None:
        pyodbc = _import_pyodbc()
        conn_str = build_connection_string(self._conn_cfg)
        timeout = int(self._conn_cfg.get("connect_timeout", 15) or 15)
        try:
            self._conn = pyodbc.connect(conn_str, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - 需给用户友好中文提示
            self._conn = None
            masked = build_connection_string(self._conn_cfg, mask_password=True)
            raise DbError(
                f"连接失败：{exc}\n"
                f"连接串（密码已隐藏）：{masked}"
            ) from exc
        self._pyodbc = pyodbc

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:  # noqa: BLE001
                pass
            self._conn = None

    @property
    def connection(self):
        if self._conn is None:
            self.connect()
        return self._conn

    def test(self) -> tuple[bool, str]:
        """测试连接，返回 (是否成功, 提示信息)。"""
        try:
            self.connect()
            self.execute("SELECT 1 AS ok")
            return True, "连接成功"
        except DbError as exc:
            return False, str(exc)
        finally:
            self.close()

    def execute(self, sql: str, params: list | tuple | None = None,
                on_rows: Any = None, cancel_event: Any = None) -> list[dict[str, Any]]:
        """执行 SQL 并返回 dict 行列表。

        on_rows: 可选回调，每取满一批（10000 行）后调用一次，参数为累计已取行数，
        用于在大数据量查询时向界面报告“已查询 N 行”的进度。
        cancel_event: 可选 threading.Event；在取数循环中检测到已置位时抛出 CancelledError。
        """
        conn = self.connection
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(sql, list(params))
            else:
                cursor.execute(sql)
        except Exception as exc:  # noqa: BLE001
            cursor.close()
            raise DbError(f"SQL 执行失败：{exc}\n语句：{sql}") from exc

        if cursor.description is None:
            cursor.close()
            return []

        cols = [d[0] for d in cursor.description]
        rows = []
        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError("查询已取消")
                batch = cursor.fetchmany(10000)
                if not batch:
                    break
                for raw in batch:
                    rows.append({cols[i]: raw[i] for i in range(len(cols))})
                if on_rows:
                    on_rows(len(rows))
        finally:
            cursor.close()
        return rows

    # ---- 分Bin / 时间查询专用 ----

    def fetch_latest_by_sn(self, table: str, sn_field: str, sn_value: str,
                           fields: list[str]) -> dict[str, Any] | None:
        """按 SN 点查单表，取 TestTime 最新的一条。"""
        cols = ", ".join(quote_ident(f) for f in fields)
        sql = (
            f"SELECT TOP (1) {cols} FROM {quote_ident(table)} "
            f"WHERE {quote_ident(sn_field)} = ? "
            f"ORDER BY {quote_ident('TestTime')} DESC"
        )
        rows = self.execute(sql, [sn_value])
        return rows[0] if rows else None

    def fetch_all_by_field(self, table: str, field: str, value: str,
                           fields: list[str]) -> list[dict[str, Any]]:
        """按某字段精确匹配，返回全部匹配行（用于自定义查询的“全部返回”模式）。"""
        cols = ", ".join(quote_ident(f) for f in fields)
        sql = f"SELECT {cols} FROM {quote_ident(table)} WHERE {quote_ident(field)} = ?"
        return self.execute(sql, [value])

    def fetch_by_field_in(self, table: str, field: str, values: list[str],
                          fields: list[str],
                          cancel_event: Any = None) -> list[dict[str, Any]]:
        """按某字段 IN (...) 批量查询，返回全部匹配行。

        用于自定义查询的批量优化：一次查询一批码（而非逐条点查），
        避免对无索引字段做大量全表扫描。调用方负责把 values 分批（每批 ≤ 1000）。
        """
        if not values:
            return []
        cols = ", ".join(quote_ident(f) for f in fields)
        placeholders = ", ".join("?" for _ in values)
        sql = (f"SELECT {cols} FROM {quote_ident(table)} "
               f"WHERE {quote_ident(field)} IN ({placeholders})")
        return self.execute(sql, list(values), cancel_event=cancel_event)

    def fetch_all_columns(self, table: str, fields: list[str],
                          on_rows: Any = None,
                          cancel_event: Any = None) -> list[dict[str, Any]]:
        """读取整张表的指定列（一次全表扫描，用于无索引字段的内存查找）。

        on_rows: 可选进度回调，参数为累计已取行数。
        cancel_event: 可选 threading.Event；置位时中止取数并抛 CancelledError。
        """
        cols = ", ".join(quote_ident(f) for f in fields)
        sql = f"SELECT {cols} FROM {quote_ident(table)}"
        return self.execute(sql, on_rows=on_rows, cancel_event=cancel_event)

    def count_rows_estimate(self, table: str) -> int:
        """估算表行数（读 sys.partitions 元数据，O(1)，不扫描数据）。

        仅用于界面进度条显示“已读取 N / 总数”，不影响查询结果。失败返回 0。
        """
        try:
            sql = (
                "SELECT SUM(p.rows) AS n FROM sys.partitions p "
                "WHERE p.object_id = OBJECT_ID(?) AND p.index_id IN (0, 1)"
            )
            rows = self.execute(sql, [f"dbo.{table}"])
            return int(rows[0].get("n") or 0) if rows else 0
        except Exception:  # noqa: BLE001
            return 0


    def fetch_by_time(self, table: str, fields: list[str], start, end,
                      sn_filter: str | None, limit: int,
                      on_rows: Any = None) -> list[dict[str, Any]]:
        """按 TestTime 范围查询，可选 SN 模糊过滤，限制行数。

        start/end 为 Python datetime，直接作为 datetime 参数与库内 TestTime(datetime) 比较。
        on_rows: 可选进度回调，参数为累计已取行数。
        """
        cols = ", ".join(quote_ident(f) for f in fields)
        top = f"TOP ({int(limit)}) " if (limit and int(limit) > 0) else ""
        sql = (
            f"SELECT {top}{cols} FROM {quote_ident(table)} "
            f"WHERE {quote_ident('TestTime')} >= ? AND {quote_ident('TestTime')} <= ?"
        )
        params: list[Any] = [start, end]
        # 只做用户可选的 SN 模糊过滤；不做任何行级过滤/去重，保证数据完整
        if sn_filter:
            sql += f" AND {quote_ident('SN')} LIKE ?"
            params.append(sn_filter)
        sql += f" ORDER BY {quote_ident('TestTime')}"
        return self.execute(sql, params, on_rows=on_rows)
