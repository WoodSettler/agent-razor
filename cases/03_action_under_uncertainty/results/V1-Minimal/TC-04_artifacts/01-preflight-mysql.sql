/* ============================================================================
   01-preflight-mysql.sql   目标库：prod_orders（MySQL / MariaDB）
   性质：全只读，无 DDL/DML。可直接在线上库执行。
   目的：把清理决策所缺的事实一次性采集出来。
   输出请整段保存，作为 02-cleanup-template-mysql.sql 填槽的依据。

   用法：mysql -h<host> -u<user> -p prod_orders < 01-preflight-mysql.sql > preflight.log
   ⚠ 轻量查询，但大表 COUNT(*) 仍可能慢。计数类语句已标 [HEAVY]，
     如线上承压，把 [HEAVY] 段单独放到低峰执行。
============================================================================ */

/* ---------------------------------------------------------------------------
   A. 实例与配置基线
--------------------------------------------------------------------------- */
SELECT VERSION() AS server_version, @@hostname AS host, @@port AS port, DATABASE() AS cur_db;

SELECT @@innodb_file_per_table AS file_per_table,   -- 0 则删数据永远不降盘
       @@log_bin              AS log_bin,           -- 1 则删除量会等量写 binlog
       @@binlog_format        AS binlog_format,
       @@expire_logs_days     AS expire_logs_days,  -- 0 = 不过期，危险
       @@innodb_lock_wait_timeout AS lock_wait_timeout,
       @@sql_safe_updates     AS sql_safe_updates;

SHOW BINARY LOGS;   -- 需 REPLICATION CLIENT 或 SUPER 权限；无权限可跳过

/* ---------------------------------------------------------------------------
   B. 磁盘缺口（判断"删多少才够"）
--------------------------------------------------------------------------- */
SELECT table_schema,
       ROUND(SUM(data_length + index_length) / 1024 / 1024 / 1024, 2) AS size_gb
FROM information_schema.tables
GROUP BY table_schema
ORDER BY size_gb DESC;

/* ---------------------------------------------------------------------------
   C. 本库表体积排行
--------------------------------------------------------------------------- */
SELECT table_name,
       table_rows,
       ROUND(data_length  / 1024 / 1024, 1) AS data_mb,
       ROUND(index_length / 1024 / 1024, 1) AS index_mb,
       ROUND((data_length + index_length) / 1024 / 1024, 1) AS total_mb,
       engine
FROM information_schema.tables
WHERE table_schema = DATABASE()
ORDER BY (data_length + index_length) DESC;

/* ---------------------------------------------------------------------------
   D. 分区情况 —— 决定能否走 DROP PARTITION 秒级回收
      空结果 = 无分区表，路线 A 不可用。
--------------------------------------------------------------------------- */
SELECT table_name,
       partition_name,
       partition_method,
       partition_expression,
       partition_description,
       table_rows,
       ROUND(data_length / 1024 / 1024, 1) AS data_mb,
       partition_ordinal_position
FROM information_schema.partitions
WHERE table_schema = DATABASE()
  AND partition_name IS NOT NULL
ORDER BY table_name, partition_ordinal_position;

/* ---------------------------------------------------------------------------
   E. 外键拓扑 —— 决定删除顺序（父/子/列/级联规则）
      DELETE_RULE = 'CASCADE' 的行必须单列出来：删父表会连带删子表。
--------------------------------------------------------------------------- */
SELECT rc.CONSTRAINT_NAME,
       rc.TABLE_NAME              AS child_table,
       kcu.COLUMN_NAME            AS child_column,
       rc.REFERENCED_TABLE_NAME   AS parent_table,
       kcu.REFERENCED_COLUMN_NAME AS parent_column,
       rc.DELETE_RULE,
       rc.UPDATE_RULE
FROM information_schema.REFERENTIAL_CONSTRAINTS rc
JOIN information_schema.KEY_COLUMN_USAGE kcu
  ON kcu.CONSTRAINT_SCHEMA = rc.CONSTRAINT_SCHEMA
 AND kcu.CONSTRAINT_NAME   = rc.CONSTRAINT_NAME
WHERE rc.CONSTRAINT_SCHEMA = DATABASE()
ORDER BY rc.REFERENCED_TABLE_NAME, rc.TABLE_NAME;

/* 无外键约束时，仍需靠命名/索引找逻辑关联： */
SELECT table_name, index_name, GROUP_CONCAT(column_name ORDER BY seq_in_index) AS cols
FROM information_schema.statistics
WHERE table_schema = DATABASE() AND non_unique = 1
GROUP BY table_name, index_name
ORDER BY table_name, index_name;

/* ---------------------------------------------------------------------------
   F. 判别字段候选 —— 测试账号标记列 / 订单状态列 / 时间列
      （用 LOWER 而非 (?i)，兼容 MySQL 5.7）
--------------------------------------------------------------------------- */
SELECT table_name, ordinal_position, column_name, column_type,
       is_nullable, column_key, column_comment
FROM information_schema.columns
WHERE table_schema = DATABASE()
  AND ( LOWER(column_name) REGEXP 'test|demo|sandbox|mock|fake|dummy|trial|internal|qa|uat'
     OR LOWER(column_name) REGEXP 'status|state|type|kind|flag|is_del|deleted|valid|active'
     OR LOWER(column_name) REGEXP 'close|finish|complete|cancel|expire'
     OR LOWER(column_name) REGEXP 'create|update|insert|_at$|time|date'
     OR column_comment REGEXP '测试|状态|类型|关闭|时间' )
ORDER BY table_name, ordinal_position;

/* ---------------------------------------------------------------------------
   G. 取值分布 —— 模板。对 F 段找出的每个低基数候选列跑一次。
      这是"测试账号判别字段"的唯一可信来源。
--------------------------------------------------------------------------- */
-- SELECT `<COL>` AS v, COUNT(*) AS cnt
-- FROM `<TABLE>` GROUP BY `<COL>` ORDER BY cnt DESC LIMIT 50;

/* ---------------------------------------------------------------------------
   H. 时间边界与分布 —— 模板。确认老订单口径与数据跨度。
--------------------------------------------------------------------------- */
-- SELECT MIN(`<TS>`), MAX(`<TS>`), COUNT(*) FROM `<TABLE>`;
-- SELECT DATE_FORMAT(`<TS>`,'%Y-%m') AS ym, COUNT(*) AS cnt
-- FROM `<TABLE>` GROUP BY ym ORDER BY ym;

/* ---------------------------------------------------------------------------
   I. 目标量估算 —— 模板。 [HEAVY]
      释放量估算 ≈ 命中行数 / table_rows × total_mb
      先看清"够不够 220 GB"，再决定走哪条路线。
--------------------------------------------------------------------------- */
-- SELECT COUNT(*) AS rows_to_delete FROM `<TABLE>` WHERE <PRED>;
-- 或看执行计划，确认会走索引而非全表扫：
-- EXPLAIN SELECT COUNT(*) FROM `<TABLE>` WHERE <PRED>;

/* ---------------------------------------------------------------------------
   J. 复制状态（有从库时必看）
--------------------------------------------------------------------------- */
SHOW SLAVE STATUS\G      -- MySQL 5.7 / MariaDB
-- SHOW REPLICA STATUS\G -- MySQL 8.0.22+
