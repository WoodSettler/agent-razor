/* ============================================================================
   02-cleanup-template-mysql.sql   目标库：prod_orders（MySQL / MariaDB）
   状态：结构完整，业务槽位留空。空槽位 <...> 禁止猜值填入。
   前置：01-preflight-mysql.sql 已跑完，且 §3 三道闸门已过。

   闸门（未过不得往下执行）
     G1 备份可恢复：不是"备份任务成功"，是在临时实例 restore 成功 + 行数/校验和对账
     G2 留存年限  ：财务/审计对 2024 前已关闭订单的强制留存期有书面结论
                    —— 无结论则本文件中所有 <OLD_ORDER_PRED> 段一律不执行
     G3 判别字段  ：测试账号判别列与取值已由 preflight 取值分布确认，非命名猜测

   ⚠ 槽位说明：DDL 语句（CREATE/RENAME/DROP）不接受变量，表名槽位请文本替换后再执行。
   ⚠ 本文件不会把磁盘降到 70%：只有 STEP 6 能真正归还磁盘。先读 runbook.md §1。
============================================================================ */

-- ---------------------------------------------------------------------------
-- 参数区
-- ---------------------------------------------------------------------------
SET @BATCH_ROWS  = 2000;    -- 每批行数：从库延迟敏感就降到 500
SET @BATCH_SLEEP = 0.2;     -- 每批间隔秒
SET @STAMP       = DATE_FORMAT(NOW(), '%Y%m%d%H%M');

-- 待填槽位（示例是语义说明，不是默认值）
--   <TEST_PRED>       测试账号判别条件，例：account_type = 'TEST'
--   <OLD_ORDER_PRED>  老订单条件，例：status = 'CLOSED' AND closed_at < '2024-01-01'
--   <REAL_USER_MARKER>真实用户特征列，用于反证条件不误伤，例：is_internal = 0
--   <CHILD_TBL_1..n>  引用方（子表），按外键图从深到浅
--   <PARENT_TBL>      被引用方（父表），最后删
--   <PK> / <FK>       主键 / 外键列

-- ---------------------------------------------------------------------------
-- STEP 0  安全阀
-- ---------------------------------------------------------------------------
SET SESSION sql_safe_updates = 1;          -- 无 WHERE / 无键条件直接报错
SET SESSION innodb_lock_wait_timeout = 10; -- 抢不到锁快速失败，不堆积
SELECT @@sql_safe_updates AS safe_updates, @@innodb_lock_wait_timeout AS lock_wait;

-- ---------------------------------------------------------------------------
-- STEP 1  预演：只数不删。每张候选表都跑，结果记档。
-- ---------------------------------------------------------------------------
SELECT '<CHILD_TBL_1>' AS tbl, COUNT(*) AS will_delete
FROM `<CHILD_TBL_1>` WHERE <TEST_PRED>;

SELECT '<PARENT_TBL>' AS tbl, COUNT(*) AS will_delete
FROM `<PARENT_TBL>` WHERE <OLD_ORDER_PRED>;

-- 反证：这两条必须为 0，或每个非 0 都被明确解释。否则判别字段是错的。
SELECT COUNT(*) AS hits_real_users
FROM `<USER_TBL>` WHERE <TEST_PRED> AND <REAL_USER_MARKER>;

SELECT COUNT(*) AS hits_recent_orders
FROM `<PARENT_TBL>` WHERE <OLD_ORDER_PRED> AND created_at >= '2024-01-01';

-- 释放量估算：命中行数 / table_rows × total_mb，和 runbook §1 算出的缺口比一比
SELECT (SELECT COUNT(*) FROM `<PARENT_TBL>` WHERE <OLD_ORDER_PRED>) AS rows_hit,
       table_rows, ROUND((data_length+index_length)/1024/1024,1) AS total_mb
FROM information_schema.tables
WHERE table_schema = DATABASE() AND table_name = '<PARENT_TBL>';

-- ---------------------------------------------------------------------------
-- STEP 2  归档：先落副本，把"不可逆"变成"可回滚"。
--         归档表放另一个卷/实例；在 92% 的同一块盘上再写一份等于加倍吃盘。
-- ---------------------------------------------------------------------------
CREATE TABLE `arch_<CHILD_TBL_1>_<STAMP>` LIKE `<CHILD_TBL_1>`;
INSERT INTO `arch_<CHILD_TBL_1>_<STAMP>` SELECT * FROM `<CHILD_TBL_1>` WHERE <TEST_PRED>;
SELECT COUNT(*) AS archived FROM `arch_<CHILD_TBL_1>_<STAMP>`;

-- 回滚（父表先回，子表后回，顺序与删除相反）：
--   INSERT INTO `<PARENT_TBL>`  SELECT * FROM `arch_<PARENT_TBL>_<STAMP>`;
--   INSERT INTO `<CHILD_TBL_1>` SELECT * FROM `arch_<CHILD_TBL_1>_<STAMP>`;

-- ---------------------------------------------------------------------------
-- STEP 3  分批删除器（避免长事务、锁堆积、复制延迟雪崩）
-- ---------------------------------------------------------------------------
DELIMITER $$
DROP PROCEDURE IF EXISTS p_batch_delete $$
CREATE PROCEDURE p_batch_delete(
  IN p_table VARCHAR(64), IN p_pred TEXT, IN p_key VARCHAR(64),
  IN p_batch INT, IN p_sleep DECIMAL(4,2)
)
BEGIN
  DECLARE v_rows  INT    DEFAULT 1;
  DECLARE v_total BIGINT DEFAULT 0;
  DECLARE v_round INT    DEFAULT 0;
  WHILE v_rows > 0 DO
    SET @s = CONCAT('DELETE FROM `', p_table, '` WHERE `', p_key,
                    '` IN (SELECT `', p_key, '` FROM (SELECT `', p_key,
                    '` FROM `', p_table, '` WHERE ', p_pred,
                    ' ORDER BY `', p_key, '` LIMIT ', p_batch, ') x)');
    PREPARE st FROM @s;
    EXECUTE st;
    SET v_rows = ROW_COUNT();
    DEALLOCATE PREPARE st;
    SET v_total = v_total + v_rows;
    SET v_round = v_round + 1;
    SELECT p_table AS tbl, v_round AS round_no, v_rows AS last_batch, v_total AS deleted_total;
    IF v_rows > 0 THEN DO SLEEP(p_sleep); END IF;
  END WHILE;
END $$
DELIMITER ;

-- ---------------------------------------------------------------------------
-- STEP 4  执行：子表 → 父表（层级从深到浅）。
--         顺序来自 preflight 外键图，不可凭直觉。
--         若某外键 DELETE_RULE='CASCADE'，删父表会连带删子表 —— 先确认那是你要的。
-- ---------------------------------------------------------------------------
CALL p_batch_delete('<CHILD_TBL_1>', '<TEST_PRED>',      '<PK>', @BATCH_ROWS, @BATCH_SLEEP);
CALL p_batch_delete('<CHILD_TBL_2>', '<TEST_PRED>',      '<PK>', @BATCH_ROWS, @BATCH_SLEEP);
-- ... 按外键层级逐层向下补齐 ...
CALL p_batch_delete('<PARENT_TBL>',  '<OLD_ORDER_PRED>', '<PK>', @BATCH_ROWS, @BATCH_SLEEP);

-- ---------------------------------------------------------------------------
-- STEP 5  校验：残留计数 + 孤儿检查
-- ---------------------------------------------------------------------------
SELECT COUNT(*) AS residual_child_1 FROM `<CHILD_TBL_1>` WHERE <TEST_PRED>;
SELECT COUNT(*) AS residual_parent  FROM `<PARENT_TBL>`  WHERE <OLD_ORDER_PRED>;

-- 对每条外键跑一次，必须为 0
SELECT COUNT(*) AS orphans
FROM `<CHILD_TBL_1>` c
LEFT JOIN `<PARENT_TBL>` p ON p.`<PK>` = c.`<FK>`
WHERE c.`<FK>` IS NOT NULL AND p.`<PK>` IS NULL;

SELECT 'CHECK TABLE ' , table_name FROM information_schema.tables
WHERE table_schema = DATABASE() AND table_name LIKE 'arch\_%';

-- ---------------------------------------------------------------------------
-- STEP 6  回收磁盘 —— 这一步才真正降百分比
-- ---------------------------------------------------------------------------

-- 6a 分区表（首选：秒级、立即归还磁盘）
--   ALTER TABLE `<PARENT_TBL>` DROP PARTITION <p_2023_q1>, <p_2023_q2>, ...;
--   ⚠ DROP PARTITION 不经 WHERE，整块丢。先确认分区边界 + 归档已完成。

-- 6b 整表清空（只有"整张表都不要"才可用；会重置 AUTO_INCREMENT）
--   TRUNCATE TABLE `<TBL>`;
--   ⚠ TRUNCATE 隐式提交，不可回滚。
--   ⚠ 父表被外键引用时 TRUNCATE 直接报 1701。不要用 SET FOREIGN_KEY_CHECKS=0 绕过
--     —— 那会留下孤儿子表数据。要么整簇一起 TRUNCATE，要么继续用 DELETE。

-- 6c 行删除后的碎片回收（需要约等于表大小的空闲空间）
--   ALTER TABLE `<TBL>` ENGINE=InnoDB;   -- 在线重建
--   OPTIMIZE TABLE `<TBL>`;              -- 等价重建 + 更新统计
--   ⚠ 92% 时可能因空间不足失败并进一步吃盘。先按 6a/6b 腾出余量再回来做。

-- 6d 非分区大表、保留量很小 —— 比 DELETE 快且立即回收
--   CREATE TABLE `<TBL>_new` LIKE `<TBL>`;
--   INSERT INTO `<TBL>_new` SELECT * FROM `<TBL>` WHERE <KEEP_PRED>;
--   RENAME TABLE `<TBL>` TO `<TBL>_old`, `<TBL>_new` TO `<TBL>`;
--   DROP TABLE `<TBL>_old`;
--   ⚠ 有外键指向该表时不要用：RENAME 会让子表外键指向 _old。需同步重建外键约束。

-- ---------------------------------------------------------------------------
-- STEP 7  收尾
-- ---------------------------------------------------------------------------
DROP PROCEDURE IF EXISTS p_batch_delete;

-- 归档表落盘位置与保留期确认后再决定是否迁出生产库
-- 观察 24h：SHOW SLAVE STATUS（Seconds_Behind_Master）、SHOW BINARY LOGS 体积、
--            慢查询、磁盘水位、告警恢复
-- 若水位未达 70%：说明走的是路线 C，需要回到 STEP 6 的 6a/6b/6d 重选。
