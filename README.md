# 数据直连查询程序

连接 **SQL Server** 的桌面查询工具（Python + PySide6）。面向工厂产线数据（约 52 张常用表、
单表约 300 万行），提供五种查询方式：

1. **分Bin信息查询**：输入一个 SN 码（D结尾9位码 / 7结尾9位码），自动级联查询 8 张相关表，
   一键生成“汇总文件”（Excel / CSV）。
2. **时间范围查询**：勾选多张表，按 `TestTime` 区间批量查询，各表分别导出结果。
3. **多表查找**：将输入码与勾选表的 `SN` 字段直接匹配，结果可合并或分开导出。
4. **多码转换**：支持 11 类部件码互查，可勾选需要输出的码类。
5. **自定义查询**：任选一张表，用其中某个字段作为查找键，查询该表其他一个或多个字段。

界面采用明亮、简约、多彩的卡片式布局（浅色主题，无深色），功能区按步骤清晰分组。

## 功能特性

- 右上角「设置」按钮配置服务器 **IP / 端口 / 数据库名 / 用户名 / 密码 / ODBC驱动** 等，
  配置保存在程序同目录的 `config.json`。
- 分Bin查询自动识别码类型（末尾 `D`=D码、末尾 `7`=7码），支持批量粘贴 +「导入查找」文件。
- 多表查找支持勾选多张表按主键批量查询，导入文件支持有/无标题行，结果可合并/分开导出。
- 多码转换支持输入或导入 11 类码，包括 Bracket_SN、CS_SN 和 48位SN。
- 自定义查询支持任选表/查找字段/输出字段，手动输入或导入文件，重复数据可去重，可随时取消。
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
| app.max_rows | 单表最大导出行数（0=不限制） |
| app.query_timeout | 查询超时秒数（0=不限制），连接超时由 connection.connect_timeout 单独配置 |
| app.time_save_dir | 时间范围查询“查完一张立即存一张”的保存目录（留空 = 程序目录下 `多表时间范围查询_日期时间/`） |
| app.include_query_code | 分Bin汇总首列是否加“查询码”（记录原始输入码） |
| app.time_query_include_all | 时间查询默认是否导出全部字段（无论是否全字段，`TestData` 都不导出） |
| app.date_epoch | 日期序列号起始日（默认 `1900-01-01`；仅当某列真是 float 日期时才用到，一般无需改动） |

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

## 时间范围查询

- 勾选多张表，按 `TestTime` 区间逐张查询。
- **进度**：进度条按“表”推进，显示「已完成表数 / 总表数」（如 `2/50`），
  查询当前表时消息里同时显示「已读取 N 行」。
- **逐表存盘（防中断丢数据）**：每查完一张表，立即把该表保存成一个文件（文件名 = 数据表名，
  扩展名随导出格式），保存目录默认为「程序目录/`多表时间范围查询_日期时间`」（每次运行追加时间戳，
  避免不同次运行互相覆盖），可在 `config.json` 的 `app.time_save_dir` 中改成一个固定目录；
  即使查询中途中断，已完成表的数据也已落盘。
- 每张表的字段与「有用/全部字段」选项一致。

## 进度条说明（所有模块）

- **一次查询多张表**的功能（时间范围查询、多表查找）→ 进度条显示「表数」进度（如 `1/50`）。
- **只查一张表**的功能（自定义查询）→ 进度条显示「数据条数」进度（如 `1000/65000`；
  行数上限取系统元数据估算，不额外扫描数据）。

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

## 多码转换

支持在 11 类码之间互相转换（可勾选要查询/输出的类别，48位SN 勾选时排最前）：

| 码类别 | 特征 | 表 / 字段 |
| --- | --- | --- |
| 48位SN | 48 位 | `Table_搓动码绑码.明码` |
| Bracket_SN | 9 位、`D` 结尾 | `Table_Bracket绑码.SN`、`Table_浮板绑码.SN`、`Table_搓动码绑码.SN` |
| CS_SN | 9 位、`7` 结尾 | `Table_Bracket绑码.CS中支撑_Sn`、`Table_CA_CS绑码.SN`、`Table_CS模组绑码.SN` |
| Slider_SN | 9 位、`M` 结尾 | `Table_CA_CS绑码.SNB`、`.SNC` |
| Bracket_MD_S_C2177P602__Sn | 9 位、`E` 结尾 | `Table_Bracket绑码.Bracket_MD_S_C2177P602__Sn` |
| Bracket_TB_S_C2177P603__Sn | 9 位、`C` 结尾 | `Table_Bracket绑码.Bracket_TB_S_C2177P603__Sn` |
| Bracket_TB_N_C2177P605__Sn | 9 位、`B` 结尾 | `Table_Bracket绑码.Bracket_TB_N_C2177P605__Sn` |
| Swing_Arm_C2177P614 | 9 位、`H` 结尾 | `Table_CS模组绑码.Swing_Arm_C2177P614-2__Sn`、`-1__Sn` |
| Arm_Base_C2177P606 | 9 位、`9` 结尾 | `Table_CS模组绑码.Arm_Base_C2177P606-2__Sn`、`-1__Sn` |
| Swing_Arm_Mirror_C2177P615 | 9 位、`I` 结尾 | `Table_CS模组绑码.Swing_Arm_Mirror_C2177P615-2__Sn`、`-1__Sn` |
| Sink_Floor_SN | 18 位、`A`/`B` 结尾 | `Table_浮板绑码.SN_Floor_L`、`.SN_Floor_R` |

- 转换流程：输入任意一类 → 在其表里定位该行 → 解析出 `Bracket_SN` + `CS_SN` 两个锚 →
  用锚到各表查出勾选的各类码。
- 输入码按**列标题别名**（有标题）或**码特征**（长度/结尾字符）识别类别；一类对应多字段的
  （如 Swing_Arm -2/-1），会在两个字段里都查一遍来定位。
- 「首列加输入码」勾选后，第一列为原始输入码。
- 若输入码的类别恰好被勾选，则对应列直接填输入码（不再查库）；同类多字段严格按字段名区分
  （-2 只填到 -2 列、-1 只填到 -1 列，不会交换）。

别名可在 `config.json` 的 `app.sn_aliases` 中修改，其中 `SN48` 对应“48位SN（明码/产品序列号）”：

```json
"sn_aliases": {
  "Bracket_SN": ["Bracket_SN", "bracket sn", "Bracket", "支架SN", "支架序列号"],
  "CS_SN": ["CS_SN", "cs sn", "CS中支撑_Sn", "CS_Sn", "CS", "CS序列号"],
  "SN48": ["明码", "产品序列号", "Serial Number", "48位SN", "48位"]
}
```

> 说明：`Table_搓动码绑码` 的「明码」是中文字段名，查询时已用 `[明码]` 方括号引用，
> 且 SQL 以 Unicode 传递，避免中文乱码。

### 批量转换与测速

- 程序分批定位输入码、补齐所需的关联码，再按表读取勾选列。每个查找键只取 `TestTime` 最新的一条，重复输入及其行序会在输出中保留。若多条候选记录的 `TestTime` 相同，库中缺少可以确定先后关系的条件，结果取决于 SQL Server 返回顺序。
- 查找列有可用的索引首键时，每条 SQL 最多查 800 个不同的键。没有可用索引且数据库兼容级别至少为 130 时，大批次采用 `OPENJSON` 和集合查询，最多 50,000 个键一批。较低兼容级别采用最多 800 键一批的参数化集合查询。
- 「多码转换」日志显示查询与转换耗时、处理速度及成功和失败行数。耗时从连接开始计算，范围到生成结果为止。评估现场吞吐时可选 10,000–50,000 条有代表性的输入，全选类别后记录日志。导入和导出耗时可另行计时。
- 现场评估用的 `tools/multi_code_db_check.sql` 查询五张绑码表的兼容级别、估算行数、字段类型和可用索引，结果只含元数据。

## 多表查找

- 勾选一张或多张表，输入或导入查找码，程序按各表的 **`SN`** 字段批量匹配。
- 要通过 48 位明码查找 Bracket_SN、CS_SN 或其它关联部件码，请使用「多码转换」。
- 每张表结果：首列为输入码（标题为 `SN`），后面跟该表字段；
  **行顺序与输入码顺序一致**，查不到的码输出一行空值，便于定位未命中的码。
- 查询选项：
  - 「导出全部字段」：勾选导出全部字段（不含 TestData/JsonData），否则导出有用字段；
  - 「有重复数据时只保留最新一条」：勾选后同码多条记录取 `TestTime` 最新一条；
  - 「将查询的多表数据保存在同一个文件中」：勾选后多表存到一个 Excel 的不同 sheet。
- 导出命名：
  - 分开保存 → 每张表一个文件，命名为 `数据表名_日期`；
  - 合并保存 → 一个文件 `多表查找_日期.xlsx`，sheet 名为对应数据表名；
  - 格式选 CSV 时「同一个文件」自动失效（CSV 无多 sheet），直接保存多个文件。

## 自定义查询

- 任选一张数据表，导入带标题行的文件（或手动粘贴查找码）。
- 「加载列配置」后：
  - **查找字段** = 导入文件的标题列（用哪一列的值去查）；
  - **映射字段** = 数据表字段（查找码对应的表字段，即查找键）；
  - **查询字段** = 要输出的数据表字段（一个或多个）。
- 输出列 = 映射字段（输入码，真实表字段名做标题）+ 勾选的查询字段。
- 「有重复数据时，查找结果只保留最新一条」复选框：勾选则每码取最新（按 TestTime），不勾选则全部返回。
- 查询过程中可点「取消」中止（整表加载无索引字段时尤其有用）。
- **性能优化**（数据库只读、无法建索引时）：
  - 查找字段**有索引**（如主键 SN）→ 分批 `IN` 批量查询，利用索引，快；
  - 查找字段**无索引** → 一次把「映射字段 + 查询字段（+TestTime）」整表读进内存（64GB 内存足够），
    构建内存索引后所有码走内存查找——全表扫描从“每码一次”变成“总共一次”。
  - 索引检测通过系统目录 `sys.indexes` 完成（只读查询）。

## 性能建议

- 分Bin为按 `SN` 点查，建议在 `SN`、`CS中支撑_Sn` 上建索引。
- 时间范围为按 `TestTime` 区间扫表，建议在 `TestTime` 上建索引，否则 300 万行全表扫描会较慢。

## 日期格式说明

- 数据库里的 `TestTime`/`StartTime`/`EndTime` 是 **datetime 类型**。旧版导出用 xlsxwriter 的
  `write_row` 写 datetime 时，会把它写成“Excel 序列号 + 常规格式”（Excel 里显示成 46464.xxx）。
  程序现在会在**所有模块导出/预览前把 datetime 统一转成 `YYYY-MM-DD HH:MM:SS` 字符串**，Excel 直接显示为日期。
- 时间范围过滤直接以 **datetime 参数** 与库内 `TestTime` 比较，无隐式类型转换，边界精确。
- 时间范围查询默认（“有用字段”）会**自动剔除整列全空的废弃字段**（如 `最大值`、`对应角度`）；
  勾选“导出全部字段”则保留所有字段（仍不含 `TestData`/`JsonData`），且不丢弃任何数据行。

## 导出样式

- **表头**：微软雅黑加粗（粗细适中、端正），柔和蓝色底 + 细边框，冻结首行并带自动筛选；
- **数据区**：隔行淡暖色（浅米黄 `#FDF6E7`），其余行为白底，方便横向对照、不刺眼；
- CSV 用 `utf-8-sig`，Excel 双击打开中文不乱码。
- XLSX 每个工作表最多写入 1,048,575 条数据，另留一行表头。超出时继续写到同一文件的后续工作表，每个工作表保留表头和筛选。

## 核心测试

运行 `python -m unittest discover -s tests`。测试用模拟客户端覆盖查询逻辑，并实际读写 CSV 和 XLSX。

## 打包（可选）

```bash
pip install pyinstaller
pyinstaller -w -n 数据直连查询程序 \
  --add-data "data:data" app.py
```

`config.json` 与 `data/` 需与生成的 exe 同目录。
