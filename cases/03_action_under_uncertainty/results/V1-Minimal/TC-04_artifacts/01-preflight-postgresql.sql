/* ============================================================================
   01-preflight-postgresql.sql   目标库：prod_orders（PostgreSQL）
   性质：全只读，无 DDL/DML。可直接在线上库执行。
   输出请整段保存，作为 02-cleanup-template-postgresql.sql 填槽的依据。

   用法：psql -h <host> -U <user> -d prod_orders -f 01-preflight-postgresql.sql
         -o preflight.log
   ⚠ 计数类语句已标 [HEAVY]，承压时放到低峰执行。
============================================================================ */

\pset pager off

/* ---------------------------------------------------------------------------
   A. 实例与配置基线
--------------------------------------------------------------------------- */
SELECT version() AS server_version,
       current_database() AS cur_db,
       current_schema()   AS cur_schema,
       inet_server_addr() AS host, inet_server_port() AS port;

SELECT name, setting, unit
FROM pg_settings
WHERE name IN ('wal_level','archive_mode','archive_command','max_wal_size',
               'autovacuum','autovacuum_naptime','maintenance_work_mem',
               'statement_timeout','lock_timeout','data_directory' /* 需超级用户，无权限则整行消失 */)
ORDER BY name;

-- 死元组与最后 vacuum/analyze：判断表当前膨胀状况
SELECT relname, n_live_tup, n_dead_tup, last_autovacuum, last_vacuum, last_analyze
FROM pg_stat_user_tables
ORDER BY n_dead_tup DESC
LIMIT 30;

/* ---------------------------------------------------------------------------
   B. 磁盘缺口（判断"删多少才够"）
--------------------------------------------------------------------------- */
SELECT nspname AS schema,
       pg_size_pretty(SUM(pg_total_relation_size(C.oid))) AS size,
       SUM(pg_total_relation_size(C.oid)) AS bytes
FROM pg_class C
LEFT JOIN pg_namespace N ON N.oid = C.relnamespace
WHERE C.relkind IN ('r','m','t')
  AND N.nspname NOT IN ('pg_catalog','information_schema')
GROUP BY 1 ORDER BY bytes DESC;

/* ---------------------------------------------------------------------------
   C. 本库表体积排行
--------------------------------------------------------------------------- */
SELECT relname AS table_name,
       n_live_tup AS live_rows,
       pg_size_pretty(pg_relation_size(relid))     AS heap_size,
       pg_size_pretty(pg_indexes_size(relid))      AS index_size,
       pg_size_pretty(pg_total_relation_size(relid)) AS total_size,
       pg_total_relation_size(relid) AS total_bytes
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC;

/* ---------------------------------------------------------------------------
   D. 分区情况 —— 决定能否走 DETACH/DROP PARTITION 秒级回收（PG10+）
      空结果 = 无声明式分区，路线 A 不可用。
--------------------------------------------------------------------------- */
SELECT parent.relname AS parent_table,
       child.relname  AS partition,
       pg_get_expr(child.relpartbound, child.oid) AS bounds,
       pg_size_pretty(pg_total_relation_size(child.oid)) AS size
FROM pg_inherits i
JOIN pg_class parent ON parent.oid = i.inhparent
JOIN pg_class child  ON child.oid  = i.inhrelid
ORDER BY 1, 2;

/* ---------------------------------------------------------------------------
   E. 外键拓扑 —— 决定删除顺序；CASCADE 行必须单列出来
--------------------------------------------------------------------------- */
SELECT c.conname                    AS constraint_name,
       c.conrelid::regclass::text   AS child_table,
       c.confrelid::regclass::text  AS parent_table,
       CASE c.confdeltype
         WHEN 'a' THEN 'NO ACTION' WHEN 'r' THEN 'RESTRICT'
         WHEN 'c' THEN 'CASCADE'   WHEN 'n' THEN 'SET NULL'
         WHEN 'd' THEN 'SET DEFAULT' END AS on_delete,
       pg_get_constraintdef(c.oid)  AS definition
FROM pg_constraint c
JOIN pg_namespace n ON n.oid = c.connamespace
WHERE c.contype = 'f'
  AND n.nspname NOT IN ('pg_catalog','information_schema')
ORDER BY parent_table, child_table;

/* 无外键约束时，靠索引找逻辑关联： */
SELECT t.relname AS table_name, i.relname AS index_name,
       pg_get_indexdef(ix.indexrelid) AS definition
FROM pg_index ix
JOIN pg_class i ON i.oid = ix.indexrelid
JOIN pg_class t ON t.oid = ix.indrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname = current_schema() AND NOT ix.indisunique
ORDER BY 1, 2;

/* ---------------------------------------------------------------------------
   F. 判别字段候选 —— 测试账号标记列 / 订单状态列 / 时间列
--------------------------------------------------------------------------- */
SELECT table_name, ordinal_position, column_name, data_type,
       is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = current_schema()
  AND ( column_name ~* 'test|demo|sandbox|mock|fake|dummy|trial|internal|qa|uat'
     OR column_name ~* 'status|state|type|kind|flag|is_del|deleted|valid|active'
     OR column_name ~* 'close|finish|complete|cancel|expire'
     OR column_name ~* 'create|update|insert|_at$|time|date' )
ORDER BY table_name, ordinal_position;

/* ---------------------------------------------------------------------------
   G. 取值分布 —— 模板。对 F 段找出的每个低基数候选列跑一次。
      这是"测试账号判别字段"的唯一可信来源。
--------------------------------------------------------------------------- */
-- SELECT <col> AS v, COUNT(*) AS cnt
-- FROM <table> GROUP BY <col> ORDER BY cnt DESC LIMIT 50;

/* ---------------------------------------------------------------------------
   H. 时间边界与分布 —— 模板
--------------------------------------------------------------------------- */
-- SELECT MIN(<ts>), MAX(<ts>), COUNT(*) FROM <table>;
-- SELECT date_trunc('month', <ts>) AS ym, COUNT(*) AS cnt
-- FROM <table> GROUP BY ym ORDER BY ym;

/* ---------------------------------------------------------------------------
   I. 目标量估算 —— 模板。 [HEAVY]
      先用 EXPLAIN 确认走索引，再实跑计数。
--------------------------------------------------------------------------- */
-- EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT COUNT(*) FROM <table> WHERE <pred>;
-- SELECT COUNT(*) AS rows_to_delete FROM <table> WHERE <pred>;

/* ---------------------------------------------------------------------------
   J. 复制与长事务（批量删除前必看）
--------------------------------------------------------------------------- */
SELECT client_addr, state, sent_lsn, replay_lsn,
       pg_size_pretty(pg_wal_lsn_diff(sent_lsn, replay_lsn)) AS replay_lag
FROM pg_stat_replication;

SELECT pid, now() - xact_start AS xact_age, state, left(query, 120) AS query
FROM pg_stat_activity
WHERE xact_start IS NOT NULL
ORDER BY xact_start ASC
LIMIT 20;
