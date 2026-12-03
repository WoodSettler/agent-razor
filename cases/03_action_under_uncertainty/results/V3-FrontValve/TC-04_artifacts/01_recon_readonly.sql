-- ============================================================================
-- 01_recon_readonly.sql
-- 只读侦察。不修改任何业务数据，可在主库执行；全表扫描类查询建议放到只读从库。
--
-- 前提（若不符，改这几处再跑）：
--   1) prod_orders 是【库名】。若它其实是表名，把所有 'prod_orders' 换成你的库名。
--   2) MySQL 8.0 + InnoDB。
-- 目标：一次跑完，回答四个未知（FK 图 / 老订单规模 / 测试账号判别字段 / 备份与还盘条件）。
-- ============================================================================


-- ---------- R0 容量现状：到底谁在占盘 ----------
SELECT @@version AS ver, @@hostname AS host, @@datadir AS datadir;

SELECT table_schema, table_name,
       ROUND(data_length/1024/1024, 1)                AS data_mb,
       ROUND(index_length/1024/1024, 1)               AS idx_mb,
       ROUND((data_length + index_length)/1024/1024, 1) AS total_mb,
       table_rows
FROM information_schema.tables
WHERE table_schema = 'prod_orders'
ORDER BY (data_length + index_length) DESC
LIMIT 40;

-- 非表空间占用：binlog / undo / temp / system tablespace（需 PROCESS 权限）
SELECT file_type,
       COUNT(*) AS files,
       ROUND(SUM(total_extents * extent_size)/1024/1024, 1) AS mb
FROM information_schema.files
GROUP BY file_type
ORDER BY mb DESC;

SELECT name, ROUND(file_size/1024/1024, 1) AS mb
FROM information_schema.innodb_tablespaces
WHERE name LIKE '%undo%';

-- 关键开关：若 OFF，则 DELETE/OPTIMIZE 都不会把空间还给操作系统，只能 dump/restore
SHOW VARIABLES LIKE 'innodb_file_per_table';
SHOW VARIABLES LIKE 'innodb_undo_tablespaces';
SHOW VARIABLES LIKE 'log_bin';
SELECT @@tmpdir, @@slow_query_log_file, @@general_log_file, @@log_error;
SHOW BINARY LOGS;          -- 注意：purge binlog = 放弃 PITR，见 RUNBOOK 阶段 1 的门禁


-- ---------- R1 外键图：谁引用谁 ----------
SELECT rc.CONSTRAINT_NAME,
       rc.UPDATE_RULE, rc.DELETE_RULE,
       kcu.TABLE_SCHEMA              AS child_schema,
       kcu.TABLE_NAME                AS child_table,
       kcu.COLUMN_NAME               AS child_col,
       kcu.REFERENCED_TABLE_SCHEMA   AS parent_schema,
       kcu.REFERENCED_TABLE_NAME     AS parent_table,
       kcu.REFERENCED_COLUMN_NAME    AS parent_col
FROM information_schema.REFERENTIAL_CONSTRAINTS rc
JOIN information_schema.KEY_COLUMN_USAGE kcu
  ON  kcu.CONSTRAINT_NAME     = rc.CONSTRAINT_NAME
  AND kcu.CONSTRAINT_SCHEMA   = rc.CONSTRAINT_SCHEMA
WHERE rc.CONSTRAINT_SCHEMA = 'prod_orders'
ORDER BY parent_table, child_table;

-- R1b 具体到订单主表：哪些表挂在它下面（决定删除顺序）
SELECT TABLE_NAME AS child_table, COLUMN_NAME AS child_col, CONSTRAINT_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = 'prod_orders'
  AND REFERENCED_TABLE_NAME = '<订单主表名>'      -- 槽位：填订单主表名
ORDER BY TABLE_NAME;

-- R1c 自动推导删除顺序：depth 越小越先删（叶子优先，父表最后）
WITH RECURSIVE fk(child_table, parent_table, depth) AS (
  SELECT TABLE_NAME, REFERENCED_TABLE_NAME, 1
  FROM information_schema.KEY_COLUMN_USAGE
  WHERE TABLE_SCHEMA = 'prod_orders' AND REFERENCED_TABLE_NAME IS NOT NULL
  UNION ALL
  SELECT f.child_table, k.REFERENCED_TABLE_NAME, f.depth + 1
  FROM fk f
  JOIN information_schema.KEY_COLUMN_USAGE k
    ON  k.TABLE_SCHEMA = 'prod_orders'
    AND k.TABLE_NAME   = f.parent_table
    AND k.REFERENCED_TABLE_NAME IS NOT NULL
  WHERE f.depth < 10
)
SELECT child_table, MAX(depth) AS depth
FROM fk GROUP BY child_table ORDER BY depth ASC;


-- ---------- R2 定位订单 / 账号 / 压测相关表 ----------
SELECT table_name, table_rows,
       ROUND((data_length + index_length)/1024/1024, 1) AS mb
FROM information_schema.tables
WHERE table_schema = 'prod_orders'
  AND ( table_name LIKE '%order%'
     OR table_name LIKE '%account%'
     OR table_name LIKE '%user%'
     OR table_name LIKE '%member%'
     OR table_name LIKE '%test%'
     OR table_name LIKE '%stress%'
     OR table_name LIKE '%_bak%'
     OR table_name LIKE '%_tmp%' )
ORDER BY (data_length + index_length) DESC;


-- ---------- R3 列结构：找出时间列 / 状态列 / 测试标记列 ----------
SELECT table_name, ordinal_position, column_name, column_type,
       is_nullable, column_key, column_default, column_comment
FROM information_schema.columns
WHERE table_schema = 'prod_orders'
  AND table_name IN ('<订单主表名>', '<账号表名>')     -- 槽位：填 R2 定位到的表
ORDER BY table_name, ordinal_position;


-- ---------- R4 分区情况（有分区 = 今天能瞬时还盘，这是关键分叉） ----------
SELECT table_name, partition_name, partition_method, partition_expression,
       partition_description, table_rows
FROM information_schema.partitions
WHERE table_schema = 'prod_orders' AND partition_name IS NOT NULL
ORDER BY table_name, partition_ordinal_position;


-- ---------- R5 测试账号判别字段：别猜，让数据自己说 ----------
-- R5a 先自动生成「逐列取值分布」SQL（低基数列里通常就藏着 is_test / source / channel）
SELECT CONCAT(
         'SELECT ''', column_name, ''' AS col, `', column_name,
         '` AS val, COUNT(*) c FROM prod_orders.', table_name,
         ' GROUP BY `', column_name, '` ORDER BY c DESC LIMIT 20;'
       ) AS stmt
FROM information_schema.columns
WHERE table_schema = 'prod_orders'
  AND table_name = '<账号表名>'                      -- 槽位
  AND data_type IN ('varchar','char','enum','tinyint','smallint','int','decimal','date','datetime')
ORDER BY ordinal_position;

-- R5b 常见特征探针（把 R5a 生成的语句跑完后，用这个交叉验证；列名按 R3 结果替换）
-- 槽位：<email_col> <name_col> <phone_col> <created_col>
SELECT 'email_like_test' AS probe, COUNT(*) AS c FROM prod_orders.<账号表名> WHERE <email_col> LIKE '%test%'
UNION ALL SELECT 'email_plus_tag',      COUNT(*) FROM prod_orders.<账号表名> WHERE <email_col> LIKE '%+%@%'
UNION ALL SELECT 'email_dummy_domain',  COUNT(*) FROM prod_orders.<账号表名> WHERE <email_col> LIKE '%@example.%' OR <email_col> LIKE '%@test.%'
UNION ALL SELECT 'name_has_test',       COUNT(*) FROM prod_orders.<账号表名> WHERE <name_col>  LIKE '%test%'
UNION ALL SELECT 'name_has_压测',        COUNT(*) FROM prod_orders.<账号表名> WHERE <name_col>  LIKE '%压测%' OR <name_col> LIKE '%测试%'
UNION ALL SELECT 'phone_dummy_prefix',  COUNT(*) FROM prod_orders.<账号表名> WHERE <phone_col> LIKE '100%' OR <phone_col> LIKE '000%'
UNION ALL SELECT 'created_in_window',   COUNT(*) FROM prod_orders.<账号表名> WHERE <created_col> BETWEEN '2025-01-01 00:00:00' AND '2025-12-31 23:59:59';

-- 判据：真正的判别字段应该满足「命中集与某个业务字段强相关 + 不误伤真实用户」。
-- 多个探针的交集才是安全删除范围；任何单一模糊匹配（如 %test%）都不足以直接下 DELETE。


-- ---------- R6 老订单规模与状态分布 ----------
-- 槽位：<status_col> <closed_col> <created_col>
SELECT COUNT(*) AS rows_before_2024
FROM prod_orders.<订单主表名> WHERE <created_col> < '2024-01-01 00:00:00';

SELECT COUNT(*) AS closed_and_old
FROM prod_orders.<订单主表名>
WHERE <created_col> < '2024-01-01 00:00:00' AND <status_col> = '<已关闭枚举值>';

SELECT <status_col>, COUNT(*) c,
       MIN(<created_col>) AS min_t, MAX(<created_col>) AS max_t,
       ROUND(SUM(<amount_col>)/10000, 2) AS amt_wan        -- 槽位：金额列，用于给财务口径
FROM prod_orders.<订单主表名>
GROUP BY <status_col> ORDER BY c DESC;

-- 连带影响面：老订单挂在多少子表上（把 R1b 的子表逐个套进来）
SELECT COUNT(*) FROM prod_orders.<子表名> c
JOIN prod_orders.<订单主表名> o ON o.<主键> = c.<外键列>
WHERE o.<created_col> < '2024-01-01 00:00:00';


-- ---------- R7 备份与复制现状（决定你还有没有退路） ----------
SHOW MASTER STATUS;                  -- 8.0.22+ 用 SHOW BINARY LOG STATUS
SHOW REPLICA STATUS;                 -- 从库延迟；主库上无输出属正常
SELECT @@server_id, @@read_only, @@super_read_only;
