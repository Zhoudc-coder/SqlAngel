# -*- coding: utf-8 -*-
"""加载打包数据资产：52 表注册表 + 分Bin 映射。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # PyInstaller 打包后，--add-data "data:data" 会把数据放到 sys._MEIPASS/data
    _DATA_DIR = Path(getattr(sys, "_MEIPASS", ".")) / "data"
else:
    _DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 时间范围查询时默认保留的“有用公共字段”（其余公共字段多为冗余/技术字段）
DEFAULT_COMMON_FIELDS = ["SN", "TestTime", "Result"]

# 任何情况下都不导出的字段：TestData/JsonData 是整条记录的 JSON 快照，内容极大，拖慢查询。
EXCLUDED_FIELDS = {"TestData", "JsonData"}


def _load(name: str) -> dict:
    p = _DATA_DIR / name
    if not p.exists():
        raise FileNotFoundError(f"缺少数据资产文件：{p}")
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


class Registry:
    def __init__(self) -> None:
        self.tables: list[dict] = _load("tables.json")
        self.bin_mapping: dict = _load("bin_mapping.json")
        self._table_by_name = {t["name"]: t for t in self.tables}

    def table_names(self) -> list[str]:
        return [t["name"] for t in self.tables]

    def get_table(self, name: str) -> dict | None:
        return self._table_by_name.get(name)

    def useful_fields(self, table: dict, include_all: bool = False) -> list[str]:
        """返回时间范围查询要导出的字段。

        include_all=False：["SN","TestTime","Result"] + 业务字段（推荐，排除冗余）。
        include_all=True ：全部字段。
        """
        if include_all:
            return [f for f in table["fields"] if f not in EXCLUDED_FIELDS]
        fields = [f for f in DEFAULT_COMMON_FIELDS if f in table["fields"]]
        fields += [f for f in table["business_fields"] if f not in fields]
        return [f for f in fields if f not in EXCLUDED_FIELDS]

    # ---- 分Bin 映射的便捷读取 ----

    def bin_headers(self, include_query_code: bool = True) -> list[str]:
        headers = []
        if include_query_code:
            headers.append("查询码")
        for step in self.bin_mapping["steps"]:
            headers += [o["name"] for o in step["outputs"]]
        return headers


_registry: Registry | None = None


def get_registry() -> Registry:
    global _registry
    if _registry is None:
        _registry = Registry()
    return _registry
