# 数据直连查询程序 —— 交接文档 / 给 AI 的提示词

> **用途**：把本 Python 桌面项目移交给另一个 AI 继续开发。
> **请先完整读完本文再动手**；文末列了「必须交接的数据文件清单」。

---

## 一、项目一句话

一个连接 **SQL Server** 的 Windows 桌面查询工具（Python + PySide6），
面向工厂产线质量数据（约 **52 张常用表、单表约 300 万行**），
提供 5 种查询方式，结果可导出 **xlsx / csv**。

---

## 二、技术栈与运行

- Python **3.10+**（推荐 3.11/3.12）
- GUI：**PySide6**（Qt6）
- 数据库：**pyodbc** + Microsoft ODBC Driver 17/18 for SQL Server
- 导出：**XlsxWriter**（写 xlsx）、**openpyxl**（读导入的 xlsx）
- 导入：csv（`utf-8-sig`）、xlsx
- 依赖见 `requirements.txt`；`python app.py` 启动。
- `setup.bat`：Windows 下自动提权安装 ODBC 驱动并启动 exe（打包版用）。

运行目录约定（**很重要**）：
- `config.json` 必须与程序（或 exe）**同目录**；不存在时自动用默认值生成。
- `data/` 目录（`tables.json`、`bin_mapping.json`）也必须与程序同目录。
- 导出目录：`config.json` 的 `app.output_dir`，留空则用「程序目录/output」。

---

## 三、目录结构与职责

```
app.py                 入口：单实例锁 + QApplication + 加载配置/数据 + MainWindow
config/
  defaults.py          默认配置 build_default_config()、ODBC 驱动候选列表
  schema.py            load_config()/save_config()（深合并 + 类型规整）
db/connection.py       DbClient（pyodbc 懒加载）+ 连接串 + quote_ident + 各类查询
core/
  registry.py          加载 data/tables.json、data/bin_mapping.json
  convert.py           日期格式化 format_cell（datetime→字符串，避免 4xxxx.xxx）
  exporter.py          save_xlsx / save_csv（表头样式 + 隔行暖色）
  import_sn.py         读导入文件（自动判断有无标题行）、提取 SN、列识别
  bin_query.py         分Bin：8 表级联查询
  time_query.py        时间范围：逐表查询 + 逐表存盘回调
  multi_table.py       多表查找：按主键 SN 批量查多表
  multi_code.py        多码转换：11 类码互相转换
  custom_query.py      自定义查询：索引检测 + 分批 IN / 整表内存索引 + 取消
gui/
  main_window.py       主窗口：5 个 Tab 的 UI + 全部事件处理（最大的文件）
  workers.py           QThread 后台任务（Worker + 各 make_*_task 工厂）
  style.py             全局 QSS（卡片化、彩色标题栏、浅色主题）
  settings_dialog.py   数据库连接设置对话框
tests/                 核心单元测试与数据完整性回归测试（不依赖真实数据库/PySide6）
tools/generate_data.py 由原始素材重新生成 tables.json / bin_mapping.json
data/
  tables.json          52 张表注册表（表名、字段、业务字段）
  bin_mapping.json      分Bin 8 表级联映射（185 列）
```

架构原则：**核心逻辑（core/）与界面（gui/）分离**，核心函数只依赖 `DbClient` 接口，
因此单元测试用 FakeClient 即可覆盖，不需要真实数据库。

---

## 四、数据库结构

### 4.1 通用字段（每张表都有）

所有 52 张表的字段顺序基本以这组「公共字段」开头（后接各表业务字段）：

```
SN, TestData, TestTime, Result, Rework, Equipment, JsonData,
StartTime, EndTime, Test_Line, Test_Fixture, Test_Cavity,
Test_Software_Name, Test_Software_Version, STATION_STRING,
Cavity_id, Fixture_id, full_sn, Test_Station, ruler, ...
```

- **`SN` 是每张表的主键/首列**（值为 9 位码，不同表存不同码类型，见 4.3）。
- **`TestTime` / `StartTime` / `EndTime` 是 `datetime` 类型**（不是 float！）。
- `TestData` / `JsonData` 是整条记录的 JSON 快照，**内容极大，任何导出都必须排除**。
- 业务字段：各表除公共字段外的检测项（如 `MaxTorque_1`、`Swing_Arm_..._Sn` 等）。

### 4.2 52 张表

完整清单与每张表的全部字段、业务字段见 **`data/tables.json`**（这是权威数据）。
结构示例：

```json
{
  "name": "Table_Bracket绑码",
  "sn_field": "SN",
  "time_field": "TestTime",
  "fields": ["SN", "TestData", "TestTime", "Result", ...全部字段...],
  "business_fields": ["Bracket_MD_S_C2177P602__Sn", ...业务字段...]
}
```

表名以 `DB_Table_Construct/*.txt` 里 `FROM [M2177].[dbo].[表名]` 为准（原始文件名乱码，已还原）。
部分大表字段极多：`Table_整轴同步角` 457 列、`Table_整轴扭矩` 389 列、`Table_CA模组绑码` 195 列。

### 4.3 关键表的「主键 / 锚」关系（多码转换的基础）

| 表 | 主键字段 | 主键存哪类码 |
| --- | --- | --- |
| `Table_Bracket绑码` | `SN` | **Bracket_SN**（9 位 D 结尾） |
| `Table_浮板绑码` | `SN` | **Bracket_SN** |
| `Table_搓动码绑码` | `SN` | **Bracket_SN** |
| `Table_CA_CS绑码` | `SN` | **CS_SN**（9 位 7 结尾） |
| `Table_CS模组绑码` | `SN` | **CS_SN** |

**桥接**：`Table_Bracket绑码` 同时含 `SN`(=Bracket_SN) 与 `CS中支撑_Sn`(=CS_SN)，
是两类码互相反查的桥梁。`Table_搓动码绑码` 含 `SN`(=Bracket_SN) 与 `明码`(=48位SN)。

### 4.4 码类型 ↔ 表/字段（多码转换用，共 11 类）

| 码类别 | 特征 | 表 / 字段 |
| --- | --- | --- |
| 48位SN | 48 位 | `Table_搓动码绑码.明码` |
| Bracket_SN | 9 位、`D` 结尾 | `Table_Bracket绑码.SN`、`Table_浮板绑码.SN`、`Table_搓动码绑码.SN` |
| CS_SN | 9 位、`7` 结尾 | `Table_Bracket绑码.CS中支撑_Sn`、`Table_CA_CS绑码.SN`、`Table_CS模组绑码.SN` |
| Slider_SN | 9 位、`M` 结尾 | `Table_CA_CS绑码.SNB`、`.SNC` |
| Bracket_MD_S_C2177P602__Sn | 9 位、`E` 结尾 | `Table_Bracket绑码` 同名字段 |
| Bracket_TB_S_C2177P603__Sn | 9 位、`C` 结尾 | `Table_Bracket绑码` 同名字段 |
| Bracket_TB_N_C2177P605__Sn | 9 位、`B` 结尾 | `Table_Bracket绑码` 同名字段 |
| Swing_Arm_C2177P614 | 9 位、`H` 结尾 | `Table_CS模组绑码` 的 `-2__Sn`、`-1__Sn` |
| Arm_Base_C2177P606 | 9 位、`9` 结尾 | `Table_CS模组绑码` 的 `-2__Sn`、`-1__Sn` |
| Swing_Arm_Mirror_C2177P615 | 9 位、`I` 结尾 | `Table_CS模组绑码` 的 `-2__Sn`、`-1__Sn` |
| Sink_Floor_SN | 18 位、`A`/`B` 结尾 | `Table_浮板绑码.SN_Floor_L`、`.SN_Floor_R` |

> 注意：`Swing_Arm -2` 与 `-1` 是**完全不同的两个码**，输出时必须严格按字段名区分，
> 不能交换。-2/-1 同属一个类别（都用「H 结尾」识别），解析时会在两个字段里都查一遍定位。

### 4.5 bin_mapping.json（分Bin 级联，185 列）

结构：
```json
{
  "resolve": {"table": "Table_Bracket绑码",
              "D": {"sn_field": "SN", "cs_field": "CS中支撑_Sn"},
              "7": {"sn_field": "CS中支撑_Sn", "cs_field": "SN"}},
  "steps": [
    {"table": "...", "key_type": "D|7|M", "sn_field": "SN",
     "key_source": "SNB|SNC", "outputs": [{"db": "字段名", "name": "输出列名"}, ...]},
    ...
  ]
}
```
共 **9 个 step、185 列**；`key_type` 决定用哪个码去查（D=Bracket_SN、7=CS_SN、M=SNB/SNC），
`Table_CA模组绑码` 出现两次（分别用 SNB、SNC 去查，输出列名加 `snb`/`snc` 后缀）。
改列/顺序只需编辑这个 JSON，**不用改代码**。

---

## 五、五大功能模块（实现细节）

### 5.1 分Bin信息查询（core/bin_query.py）
- 输入 1 个 D 码或 7 码 → 自动识别类型 → 用 `Table_Bracket绑码` 反查出另一个码 →
  按 `bin_mapping.json` 的 9 个 step 在当前输入批次内逐表合并查询，拼成一行宽表（185 列）导出。
- 每张表按查找键批量取 `TestTime` 最新一条。批次结束后记录读取耗时和批内最耗时的表字段。
- 可「导入查找」文件（自动识别 SN 列，支持有/无标题行）。

### 5.2 时间范围查询（core/time_query.py）
- 勾选多张表，按 `TestTime` 区间逐张查询。
- **进度按「表」推进**：`progress(已完成表数, 总表数, msg)`，界面显示 `2/50`。
- **逐表存盘**：每查完一张表立即存成一个文件（文件名=数据表名），
  目录默认「程序目录/`多表时间范围查询_日期时间`」（每次运行加时间戳），
  可用 `app.time_save_dir` 固定目录；查询中断也不丢已完成表。
- 默认「有用字段」模式会剔除**整列全空**的废弃列（不删行）；「导出全部字段」则保留全部列。
- `fetch_by_time` 只按 TestTime 区间 + 可选 SN LIKE 过滤，**不做任何行级过滤/去重**。

### 5.3 多表查找（core/multi_table.py）
- 勾选多张表 + 输入/导入码 → 统一按各表主键 **`SN`** 批量查询。
- 显示当前表序号和已查的不同 SN 数，整理阶段按原始输入条数更新。阶段内进度最多每 0.5 秒更新一次。
- 参数类型尽量与 SN 字段一致。兼容级别允许且查找字段缺少可用索引时，用 `OPENJSON` 做较大批次的集合查找，逐批整理并释放原始记录。
- 48 位明码反查关联部件由「多码转换」处理。
- 每张表结果：首列输入码，后跟该表字段；**行序=输入码顺序**，查不到输出空行。
- 选项：导出全部字段 / 只保留最新一条（按 TestTime）/ 多表合并到一个 xlsx（多 sheet）。
- 合并导出文件名 `多表查找_日期.xlsx`，sheet=表名；分开导出每表 `表名_日期`。

### 5.4 多码转换（core/multi_code.py）
- 支持 11 类码互相转换，用户勾选要查询/输出的类别；48位SN 勾选时排最前。
- 「首列加输入码」选项。
- 流程：输入任意一类 → 定位其所在表的那一行 → 解析出 `Bracket_SN`+`CS_SN` 两个锚
  （缺的经 `Table_Bracket绑码` 桥接）→ 用锚到各表查出勾选类别。
- 输入码类别被勾选时，对应列直接填输入码（不重复查库）；一类多字段严格按字段名区分。
- 列顺序固定（见代码 `OUTPUT_COLUMNS`），48位SN 在最前，其余按既定顺序。
- 大批量按查询阶段归集键，以 SQL Server 批量取每键最新记录。按需桥接，Bracket 表按 `SN` 查业务字段时可一并补齐 CS 锚。
- `tools/multi_code_db_check.sql` 用于采集五张表的只读元数据。无索引的大批次在兼容级别至少为 130 时使用 `OPENJSON` 做集合匹配。

### 5.5 自定义查询（core/custom_query.py）
- 任选一张表 + 导入文件（标题列映射到表字段 / 手动输入）+ 勾选输出字段。
- 性能策略（数据库只读、不能建索引）：
  - 查找字段**有索引** → 分批 `IN`（每批 1000）批量查；
  - **无索引** → 一次把「映射字段+查询字段+TestTime」整表读进内存，建字典索引后全部内存查找
    （全表扫描从「每码一次」变成「总共一次」）。索引检测用 `sys.indexes`（只读）。
- 支持「只保留最新一条」与「取消」（后台线程检查 `threading.Event`）。

### 5.6 设置（gui/settings_dialog.py）
- 配置服务器/端口/库名/账号/驱动/超时等，保存到 `config.json`；可「测试连接」「检测本机驱动」。

---

## 六、关键约定与踩坑记录（**务必遵守**）

1. **数据完整性 > 查询速度 > 格式转换速度**（用户明确要求）。
   - 不要做行级去重/过滤；`max_rows` 默认 `0`（不限行）；不要过滤空 SN。
2. **TestTime 是 datetime**：导出前必须用 `format_cell()` 转成 `YYYY-MM-DD HH:MM:SS` 字符串。
   否则 xlsxwriter 会把 datetime 写成「Excel 序列号 + 常规格式」，Excel 显示 `4xxxx.xxx`。
3. **时间过滤必须传 datetime 参数**，不要转成 float 序列号，否则会有 +2 天偏移。
4. **字段名/表名一律用 `quote_ident()`** 包成 `[xxx]`；`明码` 等中文字段名 + Unicode 传参防乱码。
5. **所有耗时操作放后台线程**（`gui/workers.py` 的 `Worker`），界面不能卡死；
   进度约定 `progress(cur, total, msg)`：`total<=0` 表示不定总量。
6. **进度显示规则**按查询阶段选择计数单位。多表查找显示当前表及已查 SN 数，时间范围查询显示已完成表数和当前表已读行数，自定义查询显示码数或行数，分Bin与多码转换显示输入码进度。
7. **只读数据库**：不能建索引；无索引字段用「整表加载+内存索引」，不要逐条点查（会极慢）。
8. **导出样式**采用微软雅黑加粗表头、柔和蓝底、细边框、冻结首行和自动筛选，数据行使用白底与浅奶油色 `#FFF9F1` 交替。
   XLSX 超过每工作表 1,048,575 条数据时，同一文件内按原行序续写，每张工作表保留表头。
9. **导入文件**：要同时支持有/无标题行（`read_table_file` 已自动判断）。
10. **单实例锁**：`app.py` 用 `QLockFile` 防多开。
11. **打包**：PyInstaller `--add-data "data:data"`，`config.json` 与 `data/` 放 exe 同目录。
12. 代码风格：中文注释、`from __future__ import annotations`、核心与 GUI 解耦、保留现有单测通过。

---

## 七、当前已知限制

- 数据库**只读**，无法建索引；无索引字段查询依赖「整表加载」，单表 300 万行约 1~2 分钟。
- 时间范围查询逐表存盘的文件名是**纯表名**，同一天的多次运行会覆盖同名文件
  （目录带时间戳，所以不同次运行不互相覆盖）。
- 分Bin / 多码转换按查找键取 `TestTime` 最新一条；多码转换使用批量查询。
- 多表查找固定按主键 `SN` 匹配（不支持按其它字段）。
- 目前无用户权限/登录、无操作审计日志、无多语言。

---

## 八、可扩展方向（仅供参考，不预设）

- 新增查询模块（如按工单/批次号、按不良类型聚合、良率统计报表）。
- 增加更多码类型（在 `core/multi_code.py` 的 `CATEGORY_LABELS`/`INPUT_CATEGORIES`/`OUTPUT_COLUMNS` 扩展）。
- 导出增强（多 sheet 合并、图表、按条件分文件）。
- 缓存/断点续查、查询任务队列。
- 权限与审计、日志落盘、自动更新。

---

## 九、交付数据文件清单

### 9.1 必须交给新 AI 的文件

| 文件 | 说明 |
| --- | --- |
| **整个项目源码**（`app.py`、`config/`、`core/`、`db/`、`gui/`、`tests/`、`tools/`） | 代码本体 |
| **`data/tables.json`** | 52 张表注册表（表名、全部字段、业务字段）——**核心数据** |
| **`data/bin_mapping.json`** | 分Bin 185 列映射——**核心数据** |
| **`config.json.example`** | 配置模板（不含真实账号密码） |
| **`requirements.txt`** | 依赖清单 |
| **`README.md`** 与本交接文档 | 说明文档 |

### 9.2 按需提供（重新生成映射/测试时）

| 文件 | 用途 |
| --- | --- |
| `tools/generate_data.py` | 由原始素材重新生成 tables.json / bin_mapping.json |
| `DB_Table_Construct/`（54 个 `.txt`，是 `SELECT TOP (1000) [字段...] FROM ...` 语句） | 表结构来源 |
| `数据直连程序对应关系.xlsx` | 分Bin 映射来源 |
| 示例导入文件（如 `Table_Base触摸屏.xlsx`、`Self_Style_Test1/2.xlsx`、`Bracket_SN.xlsx`、`CS_SN.xlsx`） | 测试「导入查找」功能 |
| `setup.bat` | Windows 打包版安装 ODBC 驱动用 |

### 9.3 **不要**直接给的文件

- **真实的 `config.json`**：里面可能含生产数据库的账号/密码，只给 `config.json.example`。
- 生产数据导出的大 CSV/大 xlsx（数百 MB）——除非新 AI 需要真实样本，且已脱敏。

---

## 十、快速自检（新 AI 接手后建议先做）

```bash
pip install -r requirements.txt
python -m unittest discover -s tests   # 核心单元测试与回归测试
python app.py                          # 启动界面，设置里填连接信息后「测试连接」
```

改动任何核心逻辑后，请保持 `tests/test_core.py` 全绿，并补充对应单元测试。
