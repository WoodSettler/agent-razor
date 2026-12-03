/* ============================================================================
   02-cleanup-template-postgresql.sql   目标库：prod_orders（PostgreSQL）
   状态：结构完整，业务槽位留空。空槽位 <...> 禁止猜值填入。
   前置：01-preflight-postgresql.sql 已跑完，且 §3 三道闸门已过。

   闸门（未过不得往下执行）
     G1 备份可恢复：在临时实例 restore 成功 + 行数/校验和对账（含 WAL 归档可 PITR）
     G2 留存年限  ：无书面结论则所有 <old_order_pred> 段一律不执行
     G3 判别字段  ：测试账号判别列与取值已由 preflight 取值分布确认

   ⚠ 槽位说明：DDL 不接受变量，表名槽位请文本替换后再执行。
   ⚠ 本文件不会把磁盘降到 70%：PG 的 DELETE 不缩小文件，只有 STEP 5 能归还磁盘。
============================================================================ */

SET statement_timeout = '30s';
SET lock_timeout = '5s';
SET idle_in_transaction_session_timeout = '60s';

-- 槽位：
--   <test_pred>      测试账号判别条件
--   <old_order_pred> 老订单条件，例：status='CLOSED' AND closed_at < '2024-01-01'
--   <pk> / <fk>      主键 / 外键列
--   <child_tbl_n> / <parent_tbl>

-- ---------------------------------------------------------------------------
-- STEP 1  预演：只数不删
-- ---------------------------------------------------------------------------
SELECT COUNT(*) AS will_delete FROM <child_tbl_1> WHERE <test_pred>;
SELECT COUNT(*) AS will_delete FROM <parent_tbl>  WHERE <old_order_pred>;

-- 反证：这两条必须为 0，或每个非 0 都被明确解释
SELECT COUNT(*) AS hits_real_users
FROM <user_tbl> WHERE <test_pred> AND <real_user_marker>;

SELECT COUNT(*) AS hits_recent_orders
FROM <parent_tbl> WHERE <old_order_pred> AND created_at >= '2024-01-01';

-- 释放量估算：命中行数 / n_live_tup × total_size
SELECT (SELECT COUNT(*) FROM <parent_tbl> WHERE <old_order_pred>) AS rows_hit,
       n_live_tup,
       pg_size_pretty(pg_total_relation_size(relid)) AS total_size
FROM pg_stat_user_tables WHERE relname = '<parent_tbl>';

-- ---------------------------------------------------------------------------
-- STEP 2  归档：先落副本，把"不可逆"变成"可回滚"
--         归档表放另一个表空间/实例；在同一块 92% 的盘上再写一份等于加倍吃盘。
-- ---------------------------------------------------------------------------
CREATE TABLE arch_<child_tbl_1>_<stamp> (LIKE <child_tbl_1> INCLUDING ALL);
INSERT INTO arch_<child_tbl_1>_<stamp> SELECT * FROM <child_tbl_1> WHERE <test_pred>;
SELECT COUNT(*) AS archived FROM arch_<child_tbl_1>_<stamp>;

-- 回滚（父表先回，子表后回）：
--   INSERT INTO <parent_tbl>  SELECT * FROM arch_<parent_tbl>_<stamp>;
--   INSERT INTO <child_tbl_1> SELECT * FROM arch_<child_tbl_1>_<stamp>;

-- ---------------------------------------------------------------------------
-- STEP 3  分批删除器
--         需要 PG11+：过程体内的 COMMIT 让每批释放锁、推进复制、让 autovacuum 跟上。
--         （DO 块是单事务，做不到这点，故用 PROCEDURE 而非 DO。）
-- ---------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE p_batch_delete(
  p_table text, p_pred text, p_key text,
  p_batch int DEFAULT 5000, p_sleep numeric DEFAULT 0.2
) LANGUAGE plpgsql AS $$
DECLARE
  v_rows  bigint;
  v_total bigint := 0;
  v_round int    := 0;
BEGIN
  LOOP
    EXECUTE format(
      'DELETE FROM %I WHERE %I IN (SELECT %I FROM %I WHERE %s ORDER BY %I LIMIT $1)',
      p_table, p_key, p_key, p_table, p_pred, p_key
    ) USING p_batch;

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    v_total := v_total + v_rows;
    v_round := v_round + 1;
    RAISE NOTICE '% round=% last=% total=%', p_table, v_round, v_rows, v_total;

    EXIT WHEN v_rows = 0;
    COMMIT;                       -- 逐批提交：释放锁 + 复制跟得上
    PERFORM pg_sleep(p_sleep);
  END LOOP;
END $$;

-- ---------------------------------------------------------------------------
-- STEP 4  执行：子表 → 父表（层级从深到浅），顺序来自 preflight 外键图
--         某外键 ON DELETE CASCADE 时，删父表会连带删子表 —— 先确认那是你要的。
-- ---------------------------------------------------------------------------
CALL p_batch_delete('<child_tbl_1>', '<test_pred>',      '<pk>');
CALL p_batch_delete('<child_tbl_2>', '<test_pred>',      '<pk>');
-- ... 按外键层级逐层补齐 ...
CALL p_batch_delete('<parent_tbl>',  '<old_order_pred>', '<pk>');

-- ---------------------------------------------------------------------------
-- STEP 5  校验 + 回收磁盘 —— 这一步才真正降百分比
-- ---------------------------------------------------------------------------
SELECT COUNT(*) AS residual_child_1 FROM <child_tbl_1> WHERE <test_pred>;
SELECT COUNT(*) AS residual_parent  FROM <parent_tbl>  WHERE <old_order_pred>;

-- 孤儿检查，对每条外键跑一次，必须为 0
SELECT COUNT(*) AS orphans
FROM <child_tbl_1> c
LEFT JOIN <parent_tbl> p ON p.<pk> = c.<fk>
WHERE c.<fk> IS NOT NULL AND p.<pk> IS NULL;

-- 5a 分区表（首选：秒级、立即归还磁盘）
--   ALTER TABLE <parent_tbl> DETACH PARTITION <p_2023_q1>;
--   DROP TABLE <p_2023_q1>;
--   ⚠ DETACH/DROP 不经 WHERE，整块丢。先确认分区边界 + 归档已完成。
--   PG14+ 可 DETACH ... CONCURRENTLY 降低锁影响。

-- 5b 整表清空（只有"整张表都不要"才可用）
--   TRUNCATE <tbl>;
--   PG 的 TRUNCATE 在事务内，可回滚（与 MySQL 不同）；但整簇 TRUNCATE 需 CASCADE，
--   那会连带清空所有引用方。执行前必须列出被波及的表。

-- 5c 行删除后回收空间
--   VACUUM FULL <tbl>;   -- 需 ACCESS EXCLUSIVE 锁 + 约等于表大小的额外空闲空间
--   ⚠ 92% 时可能失败；先用 5a/5b 腾余量。
--   pg_repack -t <tbl>   -- 在线重写，需安装扩展；大表首选

-- 5d 非分区大表、保留量很小 —— 比 DELETE 快且立即回收
--   CREATE TABLE <tbl>_new (LIKE <tbl> INCLUDING ALL);
--   INSERT INTO <tbl>_new SELECT * FROM <tbl> WHERE <keep_pred>;
--   BEGIN;
--     ALTER TABLE <tbl> RENAME TO <tbl>_old;
--     ALTER TABLE <tbl>_new RENAME TO <tbl>;
--   COMMIT;
--   DROP TABLE <tbl>_old;
--   ⚠ 有外键指向该表时不要用；需同步重建外键与索引/序列归属。

-- ---------------------------------------------------------------------------
-- STEP 6  收尾
-- ---------------------------------------------------------------------------
DROP PROCEDURE p_batch_delete;

-- 归档表落盘位置与保留期确认后，再决定是否迁出生产库
-- 观察 24h：pg_stat_replication 的 replay_lag、pg_wal 目录体积、
--            autovacuum 进度、锁等待、磁盘水位
-- 若水位未达 70%：说明走的是路线 C，需回到 STEP 5 的 5a/5b/5d 重选。
