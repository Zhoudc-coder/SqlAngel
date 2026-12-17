# -*- coding: utf-8 -*-
"""单元格值转换：把数据库返回的日期值统一成 "YYYY-MM-DD HH:MM:SS" 字符串。

背景：数据库里的 TestTime/StartTime/EndTime 是 datetime 类型；旧版导出用 xlsxwriter 的
write_row 写 datetime 时，会把它写成“Excel 序列号 + General 格式”（Excel 里显示成 46464.xxx），
所以需要在导出前转成字符串。
  1) datetime/date 值 -> 直接 strftime 成 "YYYY-MM-DD HH:MM:SS"；
  2) 若某列确实是 float 序列号（极少见），才按 epoch 转成日期，默认按 SQL Server 约定
     （0 = 1900-01-01）。
"""
from __future__ import annotations

import datetime as _dt

# 需要按日期格式化的字段名
DATETIME_FIELDS = {"TestTime", "StartTime", "EndTime"}

# 仅当某列确实是 float 序列号时才会用到（SQL Server 把 datetime 转 float 时 0 = 1900-01-01）
DEFAULT_EPOCH = "1900-01-01"


def _epoch_dt(epoch: str) -> _dt.datetime:
    return _dt.datetime.strptime(epoch, "%Y-%m-%d")


def serial_to_datetime(serial: float, epoch: str = DEFAULT_EPOCH) -> _dt.datetime:
    return _epoch_dt(epoch) + _dt.timedelta(days=serial)


def datetime_to_serial(dt: _dt.datetime, epoch: str = DEFAULT_EPOCH) -> float:
    """把 datetime 转成 float 序列号（仅供真正以 float 存储日期的列使用）。"""
    return (dt - _epoch_dt(epoch)).total_seconds() / 86400.0


def test_time_sort_key(row: dict) -> tuple[bool, object]:
    """最新记录优先选有时间的行，并用原值比较以保留时间精度。"""
    value = row.get("TestTime")
    if value is None or value == "":
        return False, ""
    return True, value


def format_cell(field_name: str, value, epoch: str = DEFAULT_EPOCH):
    """把日期字段的值转成 "YYYY-MM-DD HH:MM:SS"；非日期字段原样返回。"""
    if field_name not in DATETIME_FIELDS or value is None or value == "":
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, _dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d 00:00:00")
    if isinstance(value, (int, float)):
        try:
            return serial_to_datetime(float(value), epoch).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OverflowError, OSError):
            return value
    return value


def make_row_formatter(fields: list[str], epoch: str):
    """为固定列布局生成格式化函数，只对日期列调用日期转换。"""
    date_fields = [(i, name) for i, name in enumerate(fields) if name in DATETIME_FIELDS]

    def format_row(row: dict) -> list:
        values = [row.get(name, "") for name in fields]
        for i, name in date_fields:
            values[i] = format_cell(name, values[i], epoch)
        return values

    return format_row
