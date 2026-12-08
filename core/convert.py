# -*- coding: utf-8 -*-
"""单元格值转换：把数据库返回的“日期序列号 / 日期对象”统一成 "YYYY-MM-DD HH:MM:SS" 字符串。

背景：库里 TestTime/StartTime/EndTime 等时间列常以 float 序列号存储（直接导出会显示成
“46464.xxx”），需要转换成可读日期。转换放在 Python 侧而非 SQL 侧，理由：
  1) 按“值类型”转换，float→日期、datetime→日期、字符串→原样，能适配列类型不统一的情况，
     保证“数据没有错误”；
  2) 单表最多导出 max_rows（默认 20 万）行，Python 逐行转换的耗时相对网络拉取可忽略，
     不会拖慢查询。
"""
from __future__ import annotations

import datetime as _dt

# 需要按日期格式化的字段名（这些字段在库里常以 float 序列号存储）
DATETIME_FIELDS = {"TestTime", "StartTime", "EndTime"}

# 序列号起始日期。经实际数据反推，本系统的日期序列号采用 OLE/Excel 约定：
# 0 = 1899-12-30（与用户参照程序一致）。若换成 SQL Server 原生 float（0=1900-01-01）会差 2 天。
DEFAULT_EPOCH = "1899-12-30"


def _epoch_dt(epoch: str) -> _dt.datetime:
    return _dt.datetime.strptime(epoch, "%Y-%m-%d")


def serial_to_datetime(serial: float, epoch: str = DEFAULT_EPOCH) -> _dt.datetime:
    return _epoch_dt(epoch) + _dt.timedelta(days=serial)


def datetime_to_serial(dt: _dt.datetime, epoch: str = DEFAULT_EPOCH) -> float:
    """把 datetime 转成与库内 TestTime 一致的 float 序列号（用于时间范围过滤）。"""
    return (dt - _epoch_dt(epoch)).total_seconds() / 86400.0


def format_cell(field_name: str, value, epoch: str = DEFAULT_EPOCH):
    """把日期字段的值转成 "YYYY-MM-DD HH:MM:SS"；非日期字段原样返回。"""
    if field_name not in DATETIME_FIELDS or value is None or value == "":
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        try:
            return serial_to_datetime(float(value), epoch).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OverflowError, OSError):
            return value
    if isinstance(value, _dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d 00:00:00")
    return value
