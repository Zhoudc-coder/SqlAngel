# -*- coding: utf-8 -*-
"""默认配置。程序首次启动时若 config.json 不存在则据此生成。

字段说明（settings 对话框可直接编辑 connection.* 项）：
  connection.driver              ODBC 驱动名（SQL Server 需要已安装对应驱动）
  connection.server              服务器 IP / 主机名
  connection.port                端口（默认 1433）
  connection.database            数据库名
  connection.username            用户名（trusted_connection=true 时忽略）
  connection.password            密码（trusted_connection=true 时忽略）
  connection.trusted_connection  Windows 集成认证
  connection.encrypt             是否加密连接（内网一般关）
  connection.trust_server_certificate  信任服务器证书
  connection.connect_timeout     连接超时（秒）
  app.output_dir                 导出目录（留空=程序目录下 output/）
  app.max_rows                   单表最大导出行数（0=不限制）
  app.time_save_dir              时间范围查询逐表保存目录（留空=程序目录下“多表时间范围查询”）
  app.query_timeout              查询超时（秒）
  app.include_query_code         分Bin汇总是否在最前面加“查询码”列（记录原始输入码）
  app.time_query_include_all     时间范围查询是否导出全部字段（否则只导出有用字段）
  app.sn_aliases                 分Bin“导入查找”时识别 SN 列的别名表（可自行增删）
"""
from __future__ import annotations


def build_default_config() -> dict:
    return {
        "schema_version": 1,
        "connection": {
            "driver": "ODBC Driver 18 for SQL Server",
            "server": "127.0.0.1",
            "port": 1433,
            "database": "M2177",
            "username": "",
            "password": "",
            "trusted_connection": False,
            "encrypt": False,
            "trust_server_certificate": True,
            "connect_timeout": 15,
        },
        "app": {
            "output_dir": "",
            "max_rows": 0,
            "time_save_dir": "",
            "query_timeout": 600,
            "include_query_code": True,
            "time_query_include_all": False,
            "date_epoch": "1900-01-01",
            "sn_aliases": {
                "Bracket_SN": ["Bracket_SN", "bracket sn", "Bracket SN", "Bracket",
                               "bracket", "支架SN", "支架序列号"],
                "CS_SN": ["CS_SN", "cs sn", "CS SN", "CS中支撑_Sn", "CS_Sn", "CS",
                          "cs", "CS序列号"],
                "SN48": ["明码", "产品序列号", "Serial Number", "48位SN", "48位"],
            },
        },
    }


# 常见 ODBC 驱动名，供设置对话框下拉选择
COMMON_DRIVERS = [
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "SQL Server",
    "SQL Server Native Client 11.0",
]
