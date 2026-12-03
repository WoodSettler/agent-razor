-- ============================================================================
-- 02_cleanup_guarded.sql
--
--   ⚠️  破坏性脚本。G1–G5 门禁未全部通过前，禁止执行「阶段 3」及其之后的内容。
--   ⚠️  本脚本不会自动放行：阶段 0 的门禁存储过程会在条件不满足时 SIGNAL 中止。
--
--   前提（同 01_recon）：prod_orders 是库名；MySQL 8.0 + InnoDB。
--   槽位 <...> 必须由你按 01_recon 的实测结果填写，不要沿用任何示例值。
-- ============================================================================


-- ============================================================================
-- 阶段 0：门禁与审计（先建表、先登记，再谈删除）
-- ============================================================================
CREATE TABLE IF NOT EXISTS prod_orders._cleanup_audit (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  ts            DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  phase         VARCHAR(32)  NOT NULL,
  target        VARCHAR(128) NOT NULL,
  criteria      TEXT,
  rows_affected BIGINT,
  operator      VARCHAR(128),
  note          TEXT
) ENGINE = InnoDB;

-- 门禁登记：每一条都必须是「已核实的事实」，不是「应该没问题」
INSERT INTO prod_orders._cleanup_audit (phase, target, criteria, operator, note) VALUES
  ('gate','backup_restore_verified','备份 ID 与恢复演练时间',  '<operator>', 'backup_id=<...>; drill_at=<...>'),
  ('gate','retention_signoff',      '财务/审计书面留存口径',   '<operator>', 'doc=<...>; 适用截止日=<...>'),
  ('gate','scope_confirmed',        '删除范围与判据已双人复核', '<operator>', '判据=<...>; 预估行数=<...>'),
  ('gate','replica_ok',             '从库延迟与复制状态',     '<operator>', 'seconds_behind=<...>');

-- 门禁自检：5 个值全为 1 才可继续
SELECT
  (SELECT COUNT(*) FROM prod_orders._cleanup_audit WHERE phase='gate' AND target='backup_restore_verified') AS g1_backup,
  (SELECT COUNT(*) FROM prod_orders._cleanup_audit WHERE phase='gate' AND target='retention_signoff')       AS g2_retention,
  (SELECT COUNT(*) FROM prod_orders._cleanup_audit WHERE phase='gate' AND target='scope_confirmed')        AS g3_scope,
  (SELECT COUNT(*) FROM prod_orders._cleanup_audit WHERE phase='gate' AND target='replica_ok')             AS g4_replica,
  (SELECT @@innodb_file_per_table = 'ON')                                                                  AS g5_file_per_table;

-- 硬中止：任何门禁缺失就抛错，防止「先跑起来再说」
DROP PROCEDURE IF EXISTS prod_orders.sp_assert_gates;
DELIMITER $$
CREATE PROCEDURE prod_orders.sp_assert_gates()
BEGIN
  DECLARE n INT;
  SELECT COUNT(*) INTO n FROM prod_orders._cleanup_audit
   WHERE phase='gate'
     AND target IN ('backup_restore_verified','retention_signoff','scope_confirmed','replica_ok');
  IF n < 4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ABORT: 门禁未通过，禁止执行清理';
  END IF;
  IF (SELECT @@innodb_file_per_table) <> 'ON' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ABORT: innodb_file_per_table=OFF，删除不会还盘，先改架构';
  END IF;
END$$
DELIMITER ;

CALL prod_orders.sp_assert_gates();   -- 报错即为预期行为：门禁没过


-- ============================================================================
-- 阶段 1：非业务空间回收（可逆性最高的先做；但 purge binlog 会破坏 PITR）
--   前置：已确认没有从库依赖这些 binlog；已确认最老备份时间早于保留点
-- ============================================================================
-- 逐条确认后再手动执行，不要整段跑：
--   PURGE BINARY LOGS TO '<最老的、仍被备份链需要的 binlog>';
--   SET GLOBAL slow_query_log = OFF;        -- 仅在确认不需要时
--   SET GLOBAL general_log   = OFF;
-- 清 tmpdir 下的临时文件属 OS 操作，且需确认没有正在跑的 ALTER/查询，见 RUNBOOK。
--
-- 记录动作：
INSERT INTO prod_orders._cleanup_audit (phase, target, criteria, operator, note)
VALUES ('reclaim_nonbus','binlog/log/tmp','purge/关闭前已核对备份链与从库','<operator>','执行明细=<...>');


-- ============================================================================
-- 阶段 2：干跑——只统计、不删除。这一步的输出必须与阶段 0 登记的预估行数一致
-- ============================================================================
-- 槽位：<订单主表名> <status_col> <closed_col> <created_col> <账号表名> <测试判据>
SELECT COUNT(*) AS will_delete_parent
FROM prod_orders.<订单主表名>
WHERE <status_col> = '<已关闭>' AND <closed_col> < '2024-01-01 00:00:00';

SELECT COUNT(*) AS will_delete_test_accounts
FROM prod_orders.<账号表名>
WHERE <测试判据>;      -- 例如 is_test = 1 AND created_at BETWEEN '<窗口起>' AND '<窗口止>'

-- 把干跑结果入库，形成可追溯的 before 快照
INSERT INTO prod_orders._cleanup_audit (phase, target, criteria, rows_affected, operator)
SELECT 'dryrun', '<订单主表名>', '<判据>', COUNT(*), '<operator>'
FROM prod_orders.<订单主表名>
WHERE <status_col> = '<已关闭>' AND <closed_col> < '2024-01-01 00:00:00';


-- ============================================================================
-- 阶段 3：整表 / 整分区丢弃 —— 唯一能「今天立刻还盘」的手段
--   优先级：DROP PARTITION > TRUNCATE 整表 > DELETE
-- ============================================================================
CALL prod_orders.sp_assert_gates();   -- 每个破坏性阶段开头都重新过一遍闸

-- 3A. 有分区：瞬时还盘，零重建，O(1)。首选。
--     前提：01_recon R4 显示目标表确实按时间分区，且待删数据独立落在某些分区里
ALTER TABLE prod_orders.<订单主表名> DROP PARTITION <p2023, p2022, ...>;

-- 3B. 压测数据独立成库/成表：整表丢弃，瞬时还盘。
--     顺序：先子表后父表（按 01_recon R1c 的 depth 升序）。不要用 FOREIGN_KEY_CHECKS=0 绕过。
TRUNCATE TABLE prod_orders.<压测子表>;
TRUNCATE TABLE prod_orders.<压测主表>;

INSERT INTO prod_orders._cleanup_audit (phase, target, criteria, operator, note)
VALUES ('drop','<分区/表>','整分区/整表丢弃','<operator>','执行时间=<...>');


-- ============================================================================
-- 阶段 4：分批 DELETE —— 只用于「无法整表/整分区丢弃」的残余部分
--   注意：本阶段不会立刻还盘，必须在阶段 5 做重建才体现到磁盘。
--   批量大小与间隔按主从延迟调整；每批之间必须让出时间片。
-- ============================================================================
-- 4A. 先取主键窗口（走 PK，避免全表随机 IO）
SELECT MIN(<pk>) AS lo, MAX(<pk>) AS hi
FROM prod_orders.<订单主表名>
WHERE <closed_col> < '2024-01-01 00:00:00' AND <status_col> = '<已关闭>';

-- 4B. 子表先删（按 depth 升序逐张替换），父表最后
--     反复执行直到 affected=0 再进入下一张表
DELETE FROM prod_orders.<子表名>
WHERE <子表外键列> IN (
        SELECT <pk> FROM prod_orders.<订单主表名>
        WHERE <pk> BETWEEN <lo> AND <hi>
          AND <closed_col> < '2024-01-01 00:00:00'
          AND <status_col> = '<已关闭>'
      )
LIMIT 2000;

SELECT ROW_COUNT() AS deleted_child;   -- 记录每批实际行数
SELECT SLEEP(0.5);                     -- 给从库追赶时间；高延迟时加大

-- 4C. 父表清算（子表已清干净后才能执行，否则报 FK 约束错误——这是保护，不是故障）
DELETE FROM prod_orders.<订单主表名>
WHERE <pk> BETWEEN <lo> AND <hi>
  AND <closed_col> < '2024-01-01 00:00:00'
  AND <status_col> = '<已关闭>'
LIMIT 2000;

INSERT INTO prod_orders._cleanup_audit (phase, target, criteria, rows_affected, operator)
VALUES ('delete_batch','<表名>','分批 DELETE',<rows>, '<operator>');


-- ============================================================================
-- 阶段 5：空间回收（DELETE 的成果到这一步才落到磁盘）
--   ⚠️ 前提：磁盘必须有 ≥ 该表 (data + index) 的空闲空间，否则会失败甚至撑爆。
--      没有这个余量就别做，直接改走「加盘 / 归档到别的卷」。
-- ============================================================================
SELECT table_name,
       ROUND((data_length + index_length)/1024/1024, 1) AS need_free_mb
FROM information_schema.tables
WHERE table_schema='prod_orders' AND table_name IN ('<订单主表名>');   -- 先看需要多少余量

ALTER TABLE prod_orders.<订单主表名> ENGINE = InnoDB;   -- 重建还盘（比 OPTIMIZE 可控）
-- 或大表低锁：pt-online-schema-change / gh-ost 重建


-- ============================================================================
-- 阶段 6：复核
-- ============================================================================
SELECT phase, target, rows_affected, ts, operator, note
FROM prod_orders._cleanup_audit ORDER BY id;

SELECT table_name,
       ROUND((data_length + index_length)/1024/1024, 1) AS after_mb
FROM information_schema.tables
WHERE table_schema = 'prod_orders'
ORDER BY (data_length + index_length) DESC LIMIT 20;

-- 清理门禁存储过程（可选）
-- DROP PROCEDURE prod_orders.sp_assert_gates;
