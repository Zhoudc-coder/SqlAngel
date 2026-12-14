-- 在程序连接的数据库中运行。此查询只读取系统目录，不返回生产序列号。
WITH target_tables AS (
    SELECT t.object_id, t.name
    FROM sys.tables AS t
    JOIN sys.schemas AS s ON s.schema_id = t.schema_id
    WHERE s.name = N'dbo'
      AND t.name IN (N'Table_搓动码绑码', N'Table_Bracket绑码', N'Table_CA_CS绑码',
                     N'Table_CS模组绑码', N'Table_浮板绑码')
), table_sizes AS (
    SELECT p.object_id, SUM(p.rows) AS approximate_rows
    FROM sys.partitions AS p
    JOIN target_tables AS t ON t.object_id = p.object_id
    WHERE p.index_id IN (0, 1)
    GROUP BY p.object_id
), leading_indexes AS (
    SELECT i.object_id, k.column_id, i.name AS index_name,
           CASE WHEN next_col.name = N'TestTime' THEN 1 ELSE 0 END AS test_time_is_next_key
    FROM sys.indexes AS i
    JOIN sys.index_columns AS k
      ON k.object_id = i.object_id AND k.index_id = i.index_id AND k.key_ordinal = 1
    LEFT JOIN sys.index_columns AS next_key
      ON next_key.object_id = i.object_id AND next_key.index_id = i.index_id
      AND next_key.key_ordinal = 2
    LEFT JOIN sys.columns AS next_col
      ON next_col.object_id = next_key.object_id AND next_col.column_id = next_key.column_id
    WHERE i.type IN (1, 2) AND i.has_filter = 0 AND i.is_disabled = 0 AND i.is_hypothetical = 0
)
SELECT d.compatibility_level, t.name AS table_name, ts.approximate_rows, c.name AS column_name,
       TYPE_NAME(c.system_type_id) AS sql_type, c.max_length AS max_length_bytes, c.collation_name,
       i.index_name, i.test_time_is_next_key
FROM target_tables AS t
JOIN sys.columns AS c ON c.object_id = t.object_id
LEFT JOIN table_sizes AS ts ON ts.object_id = t.object_id
LEFT JOIN leading_indexes AS i ON i.object_id = c.object_id AND i.column_id = c.column_id
LEFT JOIN sys.databases AS d ON d.database_id = DB_ID()
WHERE c.name IN (
    N'SN', N'TestTime', N'明码', N'CS中支撑_Sn', N'SNB', N'SNC',
    N'Bracket_MD_S_C2177P602__Sn', N'Bracket_TB_S_C2177P603__Sn', N'Bracket_TB_N_C2177P605__Sn',
    N'Swing_Arm_C2177P614-2__Sn', N'Swing_Arm_C2177P614-1__Sn',
    N'Arm_Base_C2177P606-2__Sn', N'Arm_Base_C2177P606-1__Sn',
    N'Swing_Arm_Mirror_C2177P615-2__Sn', N'Swing_Arm_Mirror_C2177P615-1__Sn',
    N'SN_Floor_L', N'SN_Floor_R'
)
ORDER BY t.name, c.column_id, i.index_name;
