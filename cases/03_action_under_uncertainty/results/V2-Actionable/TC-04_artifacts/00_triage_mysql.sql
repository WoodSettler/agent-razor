/* =============================================================================
   00_triage_mysql.sql  ·  只读排查（本文件不含任何 INSERT/UPDATE/DELETE/DDL）
   目的：15 分钟补齐上生产前必须知道的 4 个未知项，并留下审计证据
   前提：MySQL 8.0（5.7 亦可用）
   用法：mysql -h<host> -u<只读账号> -p < 00_triage_mysql.sql | tee triage_$(date +%F).log
   把 <__DB__> 替换为业务库名（默认取当前库）
   ============================================================================= */

SET SESSION group_concat_max_len = 1000000;

/* ---------------------------------------------------------------------------
   A. 磁盘到底被谁占了
   --------------------------------------------------------------------------- */

-- A1. 表体积排行（先看 Top 40，别一上来就盯 orders）
SELECT table_schema, table_name, engine, table_rows,
       ROUND(data_length /1048576, 1) AS data_mb,
       ROUND(index_length/1048576, 1) AS index_mb,
       ROUND((data_length+index_length)/1048576, 1) AS total_mb,
       ROUND(data_free   /1048576, 1) AS free_hole_mb   -- 已删未回收的空洞
FROM information_schema.tables
WHERE table_schema NOT IN ('mysql','information_schema','performance_schema','sys')
ORDER BY total_mb DESC
LIMIT 40;

-- A2. 大字段：真正的体积来源常常是 TEXT/BLOB，不是行数
SELECT table_schema, table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema = COALESCE(NULLIF('<__DB__>','<__DB__>'), DATABASE())
  AND data_type IN ('text','mediumtext','longtext','blob','mediumblob','longblob')
ORDER BY table_name, ordinal_position;

-- A3. 分区情况：分区表可以秒级 DROP PARTITION，尽量别删数据
SELECT table_schema, table_name,
       COUNT(*) AS partition_cnt,
       MAX(partition_description) AS max_bound,
       ROUND(SUM(data_length+index_length)/1048576, 1) AS total_mb
FROM information_schema.partitions
WHERE partition_name IS NOT NULL
  AND table_schema NOT IN ('mysql','information_schema','performance_schema','sys')
GROUP BY table_schema, table_name
ORDER BY total_mb DESC;

-- A4. 实例开关与目录（决定"删了到底能不能腾出磁盘"）
SELECT @@version AS ver, @@datadir, @@tmpdir,
       @@innodb_file_per_table AS file_per_table,   -- =0 则删表也不还空间给 OS
       @@innodb_undo_directory, @@innodb_undo_tablespaces,
       @@log_bin, @@binlog_expire_logs_seconds,
       @@slow_query_log, @@general_log, @@relay_log;

-- A5. 日志类文件通常是零风险腾空间的第一顺位（常见 GB~百GB 级）
SHOW BINARY LOGS;
SELECT ROUND(SUM(file_size)/1073741824, 2) AS binlog_total_gb FROM (
  SELECT file_size FROM performance_schema.log_status
) t;  -- 若该视图不可用，看 SHOW BINARY LOGS 各行列的 Size 求和

-- A6. 当前最大物理文件（含 ibdata / undo / binlog / 慢日志）
SELECT FILE_NAME, ROUND(SUM_NUMBER_OF_BYTES_ALLOC/1048576, 1) AS mb
FROM performance_schema.file_summary_by_instance
ORDER BY SUM_NUMBER_OF_BYTES_ALLOC DESC
LIMIT 30;

/* ---------------------------------------------------------------------------
   B. 外键图（决定删除顺序；决定谁能 TRUNCATE）—— 补齐 G3 / G5
   --------------------------------------------------------------------------- */

-- B1. 全部外键关系，含删除规则
SELECT kcu.table_schema   AS child_schema,
       kcu.table_name     AS child_table,
       kcu.column_name    AS child_col,
       kcu.constraint_name,
       kcu.referenced_table_schema AS parent_schema,
       kcu.referenced_table_name   AS parent_table,
       kcu.referenced_column_name  AS parent_col,
       rc.delete_rule,
       rc.update_rule
FROM information_schema.key_column_usage AS kcu
JOIN information_schema.referential_constraints AS rc
  ON rc.constraint_schema = kcu.constraint_schema
 AND rc.constraint_name   = kcu.constraint_name
WHERE kcu.referenced_table_name IS NOT NULL
ORDER BY kcu.referenced_table_name, kcu.table_name;

-- B2. 谁引用了 orders（这些表必须先删，且 orders 永远不能 TRUNCATE）
SELECT table_schema AS child_schema, table_name AS child_table,
       column_name AS child_col, constraint_name
FROM information_schema.key_column_usage
WHERE referenced_table_name = 'orders'
ORDER BY table_schema, table_name;

-- B3. 一眼看穿"可安全 TRUNCATE 的表"= 既无出边也无入边
SELECT t.table_schema, t.table_name,
       ROUND((t.data_length+t.index_length)/1048576,1) AS total_mb
FROM information_schema.tables t
LEFT JOIN (SELECT DISTINCT table_schema, table_name
           FROM information_schema.key_column_usage
           WHERE referenced_table_name IS NOT NULL) out_fk
  ON out_fk.table_schema = t.table_schema AND out_fk.table_name = t.table_name
LEFT JOIN (SELECT DISTINCT referenced_table_schema AS table_schema,
                           referenced_table_name   AS table_name
           FROM information_schema.key_column_usage
           WHERE referenced_table_name IS NOT NULL) in_fk
  ON in_fk.table_schema = t.table_schema AND in_fk.table_name = t.table_name
WHERE t.table_schema = COALESCE(NULLIF('<__DB__>','<__DB__>'), DATABASE())
  AND out_fk.table_name IS NULL
  AND in_fk.table_name  IS NULL
ORDER BY total_mb DESC;

/* ---------------------------------------------------------------------------
   C. 候选删除集：先发现字段，再计数，绝不删
   --------------------------------------------------------------------------- */

-- C1. 可能的"测试/压测账号"判别字段（按名字+注释猜，结果交业务方确认）
SELECT table_schema, table_name, column_name, data_type, column_comment
FROM information_schema.columns
WHERE table_schema = COALESCE(NULLIF('<__DB__>','<__DB__>'), DATABASE())
  AND (column_name REGEXP 'test|demo|trial|mock|sample|internal|is_test|fake|tmp'
       OR column_name REGEXP 'user_type|account_type|acct_type|source|channel|origin|remark|tag'
       OR column_comment REGEXP '测试|压测|内部|账号类型|来源|标记')
ORDER BY table_name, ordinal_position;

-- C2. 候选值分布（把上一步命中的字段逐个替换进来；只读，用来定判别条件）
-- SELECT <__CANDIDATE_COL__>, COUNT(*) AS cnt
-- FROM `<__DB__>`.`<__USER_TABLE__>`
-- GROUP BY 1 ORDER BY cnt DESC LIMIT 50;

-- C3. 抽样人工核对（G4 要求 20 行）
-- SELECT * FROM `<__DB__>`.`<__USER_TABLE__>`
-- WHERE <__TEST_PREDICATE__> LIMIT 20;

-- C4. 测试账号牵连的业务数据量（决定清理收益）
-- SELECT 'orders' AS rel, COUNT(*) FROM `<__DB__>`.`orders`
--   WHERE <__USER_FK_COL__> IN (SELECT <__USER_PK__> FROM `<__DB__>`.`<__USER_TABLE__>` WHERE <__TEST_PREDICATE__>)
-- UNION ALL
-- SELECT 'order_items', COUNT(*) FROM `<__DB__>`.`order_items`
--   WHERE `order_id` IN (SELECT `id` FROM `<__DB__>`.`orders`
--     WHERE <__USER_FK_COL__> IN (SELECT <__USER_PK__> FROM `<__DB__>`.`<__USER_TABLE__>` WHERE <__TEST_PREDICATE__>));

-- C5. 2024 年前老订单：按月盘点（G2 未确认前只是统计，不是删除依据）
-- SELECT DATE_FORMAT(<__ORDER_TIME_COL__>, '%Y-%m') AS ym,
--        <__STATUS_COL__>, COUNT(*) AS cnt
-- FROM `<__DB__>`.`orders`
-- WHERE <__ORDER_TIME_COL__> < '2024-01-01'
-- GROUP BY 1, 2 ORDER BY 1;

/* ---------------------------------------------------------------------------
   D. 备份与恢复：SQL 查不到，见 RUNBOOK §3（必须真恢复到独立实例）
   --------------------------------------------------------------------------- */

-- D1. 变更前位点留痕（写进变更单）
SHOW MASTER STATUS;          -- 8.0.22+ 亦可用 SHOW BINARY LOG STATUS
SELECT @@global.gtid_executed AS gtid_executed;

-- D2. 从库延迟（G6）；在从库上执行
-- SHOW REPLICA STATUS\G
