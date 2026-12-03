/* =============================================================================
   10_postgres_variant.sql  ·  PostgreSQL 版（若 prod_orders 是 PG，用本文件）
   与 MySQL 的语义差异很大，别混用：
     - TRUNCATE 会真正归还空间给 OS；DELETE 不会（需 VACUUM FULL / pg_repack）
     - TRUNCATE ... CASCADE 会级联清空所有引用表 —— 本手册中【禁止使用 CASCADE】
   ============================================================================= */

/* --- A. 体积排行 --- */
SELECT n.nspname AS schema, c.relname AS table,
       pg_size_pretty(pg_total_relation_size(c.oid)) AS total,
       pg_size_pretty(pg_relation_size(c.oid))       AS heap,
       pg_size_pretty(pg_indexes_size(c.oid))        AS indexes,
       c.reltuples::bigint AS est_rows
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r','p') AND n.nspname NOT IN ('pg_catalog','information_schema')
ORDER BY pg_total_relation_size(c.oid) DESC
LIMIT 40;

/* --- B. 分区情况（PG 10+ 声明式分区）--- */
SELECT parent.relname AS parent, child.relname AS partition,
       pg_get_expr(child.relpartbound, child.oid) AS bound,
       pg_size_pretty(pg_total_relation_size(child.oid)) AS size
FROM pg_inherits i
JOIN pg_class parent ON parent.oid = i.inhparent
JOIN pg_class child  ON child.oid  = i.inhrelid
JOIN pg_namespace n  ON n.oid = parent.relnamespace
WHERE n.nspname = '<__SCHEMA__>'
ORDER BY parent.relname, child.relname;

/* --- C. 外键图（决定顺序；决定 TRUNCATE 是否安全）--- */
SELECT con.conname, child.relname AS child_table, parent.relname AS parent_table,
       pg_get_constraintdef(con.oid) AS def
FROM pg_constraint con
JOIN pg_class child  ON child.oid  = con.conrelid
JOIN pg_class parent ON parent.oid = con.confrelid
JOIN pg_namespace n  ON n.oid = child.relnamespace
WHERE con.contype = 'f' AND n.nspname = '<__SCHEMA__>'
ORDER BY parent.relname, child.relname;

/* --- D. WAL / 日志体积（PG 侧的零风险收益点）--- */
SELECT pg_size_pretty(sum(size)) AS wal_total FROM pg_ls_waldir();
-- 归档状态积压：
SELECT count(*) AS ready_archives FROM pg_ls_archive_statusdir() WHERE name LIKE '%.ready';
-- 槽位积压（长期不消费的复制槽会把 WAL 顶到爆）：
SELECT slot_name, active, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS retained
FROM pg_replication_slots ORDER BY 3 DESC;
-- 长期未结束事务/空闲事务会挡住 vacuum，导致表持续膨胀：
SELECT pid, state, now()-xact_start AS xact_age, query
FROM pg_stat_activity WHERE xact_start IS NOT NULL ORDER BY xact_start LIMIT 20;

/* --- E. 归档（可逆点）--- */
-- CREATE TABLE archive.orders_pre2024_closed_<__YYYYMMDD__> (LIKE <__SCHEMA__>.orders INCLUDING ALL);
-- INSERT INTO archive.orders_pre2024_closed_<__YYYYMMDD__>
-- SELECT * FROM <__SCHEMA__>.orders
-- WHERE <__ORDER_TIME_COL__> < '<__RETENTION_CUTOFF__>' AND <__STATUS_COL__> IN (<__CLOSED_STATUS__>);
-- 校验行数相等后再进入 F。

/* --- F. 删子表（分批，避免长事务与表膨胀）--- */
-- DELETE FROM <__SCHEMA__>.order_items
-- WHERE ctid IN (SELECT ctid FROM <__SCHEMA__>.order_items oi
--                USING orders o WHERE o.id = oi.order_id
--                  AND o.<__ORDER_TIME_COL__> < '<__RETENTION_CUTOFF__>' LIMIT 5000);
-- 重复至 0 行。注意：PG 的 DELETE 同样不释放空间，还会加剧膨胀。

/* --- G. 真腾空间（三选一）--- */
-- G-A 分区表：DETACH 后 DROP（最快，PG 12+ 支持 CONCURRENTLY 降低锁）
--   ALTER TABLE <__SCHEMA__>.orders DETACH PARTITION <__SCHEMA__>.orders_<__YYYYMM__>;
--   DROP TABLE <__SCHEMA__>.orders_<__YYYYMM__>;
--
-- G-B 非分区大表：重建保留集（与 MySQL 同理）
--   CREATE TABLE <__SCHEMA__>.orders_new (LIKE <__SCHEMA__>.orders INCLUDING ALL);
--   INSERT INTO <__SCHEMA__>.orders_new SELECT * FROM <__SCHEMA__>.orders WHERE <__KEEP_PREDICATE__>;
--   -- 校验后在同一事务内切换（外键需先重建指向）
--   BEGIN; ALTER TABLE <__SCHEMA__>.orders RENAME TO orders_old_<__YYYYMMDD__>;
--          ALTER TABLE <__SCHEMA__>.orders_new RENAME TO orders;
--          -- 重建子表 FK 指向新表；校验无孤儿后 COMMIT
--   COMMIT;  DROP TABLE <__SCHEMA__>.orders_old_<__YYYYMMDD__>;
--
-- G-C 整表作废：TRUNCATE（会归还空间，但会取 AccessExclusiveLock）
--   TRUNCATE TABLE <__SCHEMA__>.<__TABLE__> RESTRICT;   -- 必须 RESTRICT，禁止 CASCADE
--
-- G-D 只删了部分行：VACUUM FULL（需等量空闲空间 + AccessExclusiveLock，生产中通常不可接受）
--   优先 pg_repack，可在线重建：pg_repack --table=<__TABLE__> --no-superuser-check

/* --- H. 验证 --- */
--   SELECT pg_size_pretty(pg_database_size('<__DB__>'));   -- 或 \l+
--   df -h
--   SELECT * FROM pg_stat_replication;                     -- 从库追平
