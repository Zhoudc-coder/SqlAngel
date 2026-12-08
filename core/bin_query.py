# -*- coding: utf-8 -*-
"""分Bin信息查询：输入 D码(Bracket_SN) 或 7码(CS_SN)，级联查出 8 张表的字段。

流程：
  1) 识别输入码类型（末尾 D=“D结尾9位码”、末尾 7=“7结尾9位码”）。
  2) 用该码在 Table_Bracket绑码 中反查出另一个码（SN <-> CS中支撑_Sn）。
  3) 按 bin_mapping.json 的 steps 顺序逐表点查（取 TestTime 最新一条）。
  4) M码表（Table_CA模组绑码）用 CA_CS绑码 查出的 SNB/SNC 分别再查一次。
"""
from __future__ import annotations

from typing import Any, Callable

from db.connection import DbClient, DbError
from .convert import format_cell
from .registry import Registry

ProgressFn = Callable[[int, int, str], None]


def detect_code_type(code: str) -> str | None:
    """返回 'D' / '7' / 'M' / None（无法识别）。"""
    c = (code or "").strip()
    if not c:
        return None
    last = c[-1].upper()
    if last in ("D", "7", "M"):
        return last
    return None


def _resolve_bracket_sn(client: DbClient, mapping: dict, code: str, code_type: str) -> tuple[str, str]:
    """返回 (Bracket_SN, CS_SN)。查不到则抛 DbError。"""
    table = mapping["resolve"]["table"]
    spec = mapping["resolve"][code_type]
    sn_field = spec["sn_field"]
    cs_field = spec["cs_field"]
    row = client.fetch_latest_by_sn(table, sn_field, code, [sn_field, cs_field])
    if not row:
        raise DbError(f"在 {table} 中未找到该码（{code}）对应的绑码记录。")
    if code_type == "D":
        return str(row.get(sn_field) or ""), str(row.get(cs_field) or "")
    return str(row.get(cs_field) or ""), str(row.get(sn_field) or "")


def _query_step(client: DbClient, step: dict, key_value: str,
                date_epoch: str) -> list[tuple[str, Any]]:
    """按一步查询，返回 [(output_name, value), ...]。"""
    fields = [o["db"] for o in step["outputs"]]
    row = client.fetch_latest_by_sn(step["table"], step["sn_field"], key_value, fields) if key_value else None
    if row is None:
        return [(o["name"], "") for o in step["outputs"]]
    return [(o["name"], format_cell(o["db"], row.get(o["db"], ""), date_epoch))
            for o in step["outputs"]]


def run_bin_query(client: DbClient, registry: Registry, codes: list[str],
                  include_query_code: bool = True,
                  date_epoch: str = "1900-01-01",
                  progress: ProgressFn | None = None) -> dict:
    """执行分Bin查询。

    返回：
      {
        "headers": [...],
        "rows": [[...], ...],      # 与 codes 一一对应（失败行用空值填充）
        "errors": [ {code, error}, ... ]
      }
    """
    mapping = registry.bin_mapping
    steps = mapping["steps"]
    headers = registry.bin_headers(include_query_code)
    rows: list[list[Any]] = []
    errors: list[dict] = []

    total = len(codes)
    for idx, raw in enumerate(codes):
        code = raw.strip()
        if progress:
            progress(idx + 1, total, f"查询 {code}")

        row_out = [code] if include_query_code else []
        try:
            if not code:
                raise DbError("空码，跳过。")
            code_type = detect_code_type(code)
            if code_type not in ("D", "7"):
                raise DbError(
                    f"无法识别的码类型（{code}）。分Bin查询只接受 D结尾9位码 或 7结尾9位码。"
                )

            bracket_sn, cs_sn = _resolve_bracket_sn(client, mapping, code, code_type)
            # 供 M 码表使用的 SNB/SNC（先置空，查 CA_CS绑码 后回填）
            m_codes: dict[str, str] = {"SNB": "", "SNC": ""}

            for step in steps:
                key_type = step["key_type"]
                if key_type == "D":
                    key_value = bracket_sn
                elif key_type == "7":
                    key_value = cs_sn
                else:  # M
                    key_value = m_codes.get(step.get("key_source", ""), "")

                pairs = _query_step(client, step, key_value, date_epoch)
                # 记录 SNB/SNC 供后续 M 码表使用
                if step["table"] == "Table_CA_CS绑码":
                    row_map = dict(pairs)
                    m_codes["SNB"] = str(row_map.get("SNB") or "")
                    m_codes["SNC"] = str(row_map.get("SNC") or "")
                row_out += [v for _, v in pairs]
        except DbError as exc:
            errors.append({"code": code, "error": str(exc)})
            # 失败行用空值填充，保持与 headers 对齐
            row_out += [""] * (len(headers) - len(row_out))

        rows.append(row_out)

    return {"headers": headers, "rows": rows, "errors": errors}
