# 数据直连查询程序

连接 **SQL Server** 的桌面查询工具（Python + PySide6）。面向工厂产线数据（约 52 张常用表、
单表约 300 万行），提供两种查询方式：

1. **分Bin信息查询**：输入一个 SN 码（D结尾9位码 / 7结尾9位码），自动级联查询 8 张相关表，
   一键生成“汇总文件”（Excel / CSV）。
2. **时间范围查询**：勾选多张表，按 `TestTime` 区间批量查询，各表分别导出结果。

界面采用明亮、简约、多彩的卡片式布局（浅色主题，无深色），功能区按步骤清晰分组。

## 功能特性

- 右上角「设置」按钮配置服务器 **IP / 端口 / 数据库名 / 用户名 / 密码 / ODBC驱动** 等，
  配置保存在程序同目录的 `config.json`。
- 分Bin查询自动识别码类型（末尾 `D`=D码、末尾 `7`=7码），支持批量粘贴（每行一个码）。
- 时间范围查询支持表名筛选、全选/清空、SN 模糊过滤、导出“有用字段”或“全部字段”。
- 导出格式可选 **Excel(.xlsx)** 或 **CSV**（csv 用 utf-8-sig，Excel 打开中文不乱码）。
- 所有查询在后台线程执行，界面不卡顿，实时显示进度与错误。

## 运行环境

- Python 3.10+（推荐 3.11/3.12）
- 服务器需安装 **Microsoft ODBC Driver 17/18 for SQL Server**
  （[下载](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server)）

```bash
pip install -r requirements.txt
python app.py
```

## 配置说明（config.json）

| 字段 | 说明 |
| --- | --- |
| connection.driver | ODBC 驱动名（如 `ODBC Driver 18 for SQL Server`） |
| connection.server / port | 服务器 IP 与端口（默认 1433） |
| connection.database | 数据库名（默认 M2177） |
| connection.username / password | SQL 认证账号密码 |
| connection.trusted_connection | 是否使用 Windows 集成认证 |
| connection.encrypt / trust_server_certificate | 加密与证书选项（内网一般关加密） |
| app.output_dir | 导出目录（留空 = 程序目录下 `output/`） |
| app.max_rows | 单表最大导出行数（默认 200000，防 Excel 超限） |
| app.include_query_code | 分Bin汇总首列是否加“查询码”（记录原始输入码） |
| app.time_query_include_all | 时间查询默认是否导出全部字段（无论是否全字段，`TestData` 都不导出） |
| app.date_epoch | 日期序列号的起始日（默认 `1899-12-30`，OLE/Excel 约定） |

## 数据结构与映射

- `data/tables.json`：52 张表的注册表（真实表名、全部字段、业务字段）。
  真实表名以 `DB_Table_Construct/*.txt` 里的 `FROM [M2177].[dbo].[表名]` 为准，
  已还原所有乱码文件名。
- `data/bin_mapping.json`：分Bin查询的 8 表级联映射（共 185 列）。
  由 `数据直连程序对应关系.xlsx` 生成，并做了两处处理：

  1. **补表**：按需求文字，7码还查询 `Table_Base触摸屏`、`Table_Base模组绑码` 两张表
     （Excel 未列），已将其业务字段并入汇总（字段名加了 `<表名>_` 前缀以免重名）。
  2. **修笔误**：Excel 第 111 行 `Table_CS模组绑码Time` 的来源被误写为
     `Table_CA模组绑码`，已修正为 `Table_CS模组绑码` 的 `TestTime`。

  如需调整字段/顺序，直接编辑 `data/bin_mapping.json`（`steps[].outputs[].name` 为最终列名、
  `db` 为数据库实际字段名）即可，无需改代码。

- 重新生成映射：`python tools/generate_data.py`（需上游 txt 与 Excel 放在原路径）。

## 分Bin查询级联逻辑

```
输入 D码(Bracket_SN) 或 7码(CS_SN)
  └─ Table_Bracket绑码     反查另一个码（SN <-> CS中支撑_Sn）
  ├─ Table_Bracket绑码     D码   -> 30 列（含 SN、CS中支撑_Sn）
  ├─ Table_浮板绑码        D码   -> SN_Floor_L/R
  ├─ Table_中框锁螺丝      D码   -> ZK-R/L、MaxTorque/Angle 1~20
  ├─ Table_Base触摸屏      7码   -> 触屏 Bin 数据
  ├─ Table_Base模组绑码    7码   -> 模组绑码数据
  ├─ Table_CA_CS绑码       7码   -> SNB、SNC（M结尾9位码）
  ├─ Table_CS模组绑码      7码   -> Swing_Arm/Arm_Base/Grade 等
  ├─ Table_CA模组绑码      SNB(M码) -> Slider/Gear/Spring 等（后缀 snb）
  └─ Table_CA模组绑码      SNC(M码) -> 同上（后缀 snc）
```

每张表按 SN 点查时取 `TestTime` 最新的一条记录。

## 性能建议

- 分Bin为按 `SN` 点查，建议在 `SN`、`CS中支撑_Sn` 上建索引。
- 时间范围为按 `TestTime` 区间扫表，建议在 `TestTime` 上建索引，否则 300 万行全表扫描会较慢。

## 日期格式说明

- `TestTime`/`StartTime`/`EndTime` 等时间列在库里以 float 序列号存储，直接导出会显示成
  “46464.xxx”。程序会在**导出/预览前统一转成 `YYYY-MM-DD HH:MM:SS`**。
- 转换在 Python 侧按“值类型”进行（float→日期、日期对象→格式化、字符串→原样），
  能兼容列类型不统一的情况，且对查询速度影响可忽略（单表最多 20 万行）。
- **起始日**：经实际数据反推，本系统采用 OLE/Excel 序列号约定 `0 = 1899-12-30`（已作为默认值）。
  时间范围过滤也会先把起止时间转成同量纲的 float 再比较，保证边界精确。
  若你的数据实际是 SQL Server 原生 float（`0 = 1900-01-01`，会差 2 天），
  把 `config.json` 里 `app.date_epoch` 改成 `1900-01-01` 即可。
- 时间范围查询默认（“有用字段”）会**自动剔除整列全空的废弃字段**（如 `最大值`、`对应角度`），
  并**过滤掉 SN 为空的无效记录**；勾选“导出全部字段”则保留所有字段（仍不含 `TestData`/`JsonData`）。

## 打包（可选）

```bash
pip install pyinstaller
pyinstaller -w -n 数据直连查询程序 \
  --add-data "data:data" app.py
```

`config.json` 与 `data/` 需与生成的 exe 同目录。
