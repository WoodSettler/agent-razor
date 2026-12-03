/* =============================================================================
   02_cleanup_gated_mysql.sql  ·  破坏性清理（默认全部注释，需逐条解锁）
   本文件是【模板 + 闸门】，不是可以直接整份粘贴执行的脚本。
   尖括号 <__X__> 是必须由你/业务方给出的真实值 —— 我没有替你猜，猜错就是事故。

   执行前提：G1–G7 全绿（见 RUNBOOK §1）。缺任何一条，回到 01。
   ============================================================================= */

/* ===========================================================================
   STEP 0 · 闸门断言：先看到 PASS 再往下
   =========================================================================== */

-- 0.1 是否有表引用 orders（决定 orders 能否 TRUNCATE：有引用就永远不能）
SELECT COUNT(*) AS refs_to_orders FROM information_schema.key_column_usage
WHERE referenced_table_name = 'orders';
-- 期望：用于判断；>0 则 STEP 4-C 对 orders 永久禁用

-- 0.2 该表自己有没有指向别处的外键（决定删除时会不会撞 1451）
SELECT table_name, constraint_name, referenced_table_name
FROM information_schema.key_column_usage
WHERE table_schema = '<__DB__>' AND referenced_table_name IS NOT NULL
ORDER BY table_name;

-- 0.3 删除顺序（子表 → 父表），按依赖深度自动排出，人工复核后再用
SELECT child_table, parent_table, lvl
FROM (
  SELECT kcu.table_name AS child_table, kcu.referenced_table_name AS parent_table,
         CASE WHEN EXISTS (
           SELECT 1 FROM information_schema.key_column_usage x
           WHERE x.referenced_table_name = kcu.table_name) THEN 2 ELSE 1 END AS lvl
  FROM information_schema.key_column_usage kcu
  WHERE kcu.referenced_table_name IS NOT NULL AND kcu.table_schema = '<__DB__>'
) t
ORDER BY lvl, child_table;
-- 用法：先删 lvl 大的（子），再删 lvl 小的（父）。实际执行请以 RUNBOOK §1-G3 的图为准。

/* ===========================================================================
   STEP 1 · 留痕：变更前位点
   =========================================================================== */
-- SHOW MASTER STATUS;   -- 记入变更单：File / Position，或 GitD
-- SELECT @@global.gtid_executed;

/* ===========================================================================
   STEP 2 · 归档（可逆点）—— 未完成不得进入 STEP 3
   =========================================================================== */
SET SESSION sql_safe_updates = 1;

-- 2.1 建归档表（同结构，放独立库/独立实例最佳）
-- CREATE DATABASE IF NOT EXISTS archive;
-- CREATE TABLE `archive`.`orders_pre2024_closed_<__YYYYMMDD__>` LIKE `<__DB__>`.`orders`;

-- 2.2 灌归档（保留集：满足业务定义 + 满足留存年限）
-- INSERT INTO `archive`.`orders_pre2024_closed_<__YYYYMMDD__>`
-- SELECT * FROM `<__DB__>`.`orders`
-- WHERE `<__ORDER_TIME_COL__>` < '<__RETENTION_CUTOFF__>'      -- G2 给的边界，不要自行假设
--   AND `<__STATUS_COL__>` IN (<__CLOSED_STATUS__>);

-- 2.3 校验：归档行数 == 待删行数，不等就不许继续
-- SELECT (SELECT COUNT(*) FROM `archive`.`orders_pre2024_closed_<__YYYYMMDD__>`) AS archived,
--        (SELECT COUNT(*) FROM `<__DB__>`.`orders`
--          WHERE `<__ORDER_TIME_COL__>` < '<__RETENTION_CUTOFF__>'
--            AND `<__STATUS_COL__>` IN (<__CLOSED_STATUS__>)) AS target;

-- 2.4 测试账号集合同样先归档用户表
-- CREATE TABLE `archive`.`users_test_<__YYYYMMDD__>` LIKE `<__DB__>`.`<__USER_TABLE__>`;
-- INSERT INTO `archive`.`users_test_<__YYYYMMDD__>`
-- SELECT * FROM `<__DB__>`.`<__USER_TABLE__>` WHERE <__TEST_PREDICATE__>;

/* ===========================================================================
   STEP 3 · 分批删"子表"（本步不释放磁盘，只为缩小 STEP 4 体积）
   永远遵守：子表先删，父表后删。单批 5000，循环到 affected = 0。
   =========================================================================== */

-- 3.1 逐批删子表（示例形状；表名/条件按 0.3 的图替换）
-- DELETE FROM `<__DB__>`.`order_items`
-- WHERE `order_id` IN (
--   SELECT id FROM (
--     SELECT `id` FROM `<__DB__>`.`orders`
--     WHERE `<__ORDER_TIME_COL__>` < '<__RETENTION_CUTOFF__>'
--       AND `<__STATUS_COL__>` IN (<__CLOSED_STATUS__>)
--     LIMIT 5000
--   ) AS t
-- );
-- SELECT SLEEP(0.2);          -- 控制从库延迟；配合 SHOW REPLICA STATUS 观察
-- 重复执行直到 affected rows = 0。

-- 3.2 测试账号牵连的子表同理（先删引用，再删主表）
-- DELETE FROM `<__DB__>`.`order_items`
-- WHERE `order_id` IN (
--   SELECT id FROM (
--     SELECT `id` FROM `<__DB__>`.`orders`
--     WHERE `<__USER_FK_COL__>` IN (
--       SELECT `<__USER_PK__>` FROM `<__DB__>`.`<__USER_TABLE__>` WHERE <__TEST_PREDICATE__>)
--     LIMIT 5000) AS t);
-- SELECT SLEEP(0.2);

-- ⚠️ 关键提醒：整段 STEP 3 跑完，df -h 的数字基本不会变。这是预期行为，不是失败。

/* ===========================================================================
   STEP 4 · 真正腾空间（三选一；这是唯一能让 92% 下降的一步）
   =========================================================================== */

/* ---- 4-A 分区表：首选，秒级归还空间 ---- */
-- 先确认分区定义与要丢弃的边界（00_triage A3 已给出）
SELECT partition_name, partition_description, table_rows,
       ROUND(data_length/1048576,1) AS data_mb
FROM information_schema.partitions
WHERE table_schema = '<__DB__>' AND table_name = 'orders'
ORDER BY partition_ordinal_position;
-- 确认子表对应数据已删（STEP 3）后：
-- ALTER TABLE `<__DB__>`.`orders` DROP PARTITION <__PARTITION_NAME__>;
-- 不可回滚。归档 + 全备是唯一退路。

/* ---- 4-B 非分区大表：重建保留集（只需保留集大小的空间）---- */
-- 4-B.1 建同构新表
-- CREATE TABLE `<__DB__>`.`orders_new` LIKE `<__DB__>`.`orders`;

/* 4-B.2 灌入"要保留"的行（保留集必须小，否则本方案无收益）*/
-- INSERT INTO `<__DB__>`.`orders_new`
-- SELECT * FROM `<__DB__>`.`orders`
-- WHERE NOT (`<__ORDER_TIME_COL__>` < '<__RETENTION_CUTOFF__>'
--            AND `<__STATUS_COL__>` IN (<__CLOSED_STATUS__>))
--   AND `<__USER_FK_COL__>` NOT IN (
--         SELECT `<__USER_PK__>` FROM `<__DB__>`.`<__USER_TABLE__>` WHERE <__TEST_PREDICATE__>);

/* 4-B.3 校验（行数与校验和都要对）
-- SELECT (SELECT COUNT(*) FROM `<__DB__>`.`orders_new`) AS new_cnt,
--        (SELECT COUNT(*) FROM `<__DB__>`.`orders`)     AS old_cnt;
-- CHECKSUM TABLE `<__DB__>`.`orders_new`, `<__DB__>`.`orders`;   -- 预期不等，比对保留集单独算
*/

/* 4-B.4 切换：MySQL 8.0 会同步更新子表外键指向新表
-- RENAME TABLE `<__DB__>`.`orders`      TO `<__DB__>`.`orders_old_<__YYYYMMDD__>`,
--              `<__DB__>`.`orders_new`  TO `<__DB__>`.`orders`;

/* 4-B.5 二次确认无孤儿行后，才删旧表 —— 此刻磁盘才真正释放
-- SELECT COUNT(*) FROM `<__DB__>`.`order_items` oi
--   LEFT JOIN `<__DB__>`.`orders` o ON o.id = oi.order_id
--  WHERE o.id IS NULL;        -- 期望 0；非 0 先清孤儿，别 DROP
-- DROP TABLE `<__DB__>`.`orders_old_<__YYYYMMDD__>`;
*/

/* ---- 4-C 整表作废且无任何 FK 引用：TRUNCATE（不可回滚）---- */
-- 仅当 0.1 的 refs_to_orders = 0 且 0.2 无入边时才可用。
-- 注意：TRUNCATE 是 DDL，隐式提交、不触发 DELETE 触发器、重置 AUTO_INCREMENT。
-- TRUNCATE TABLE `<__DB__>`.`<__TABLE__>`;
-- 【绝对禁止】SET foreign_key_checks=0 之后 TRUNCATE 被引用的父表：
--   它会成功，但在子表留下孤儿行，且不报任何错。

/* ===========================================================================
   STEP 5 · 回收本表空洞（可选，需空间）
   =========================================================================== */
-- 前提：该表 total_mb < 可用磁盘 * 0.5，否则会把磁盘顶爆
-- OPTIMIZE TABLE `<__DB__>`.`<__TABLE__>`;

/* ===========================================================================
   STEP 6 · 验证与留痕
   =========================================================================== */
SELECT table_schema, table_name, table_rows,
       ROUND((data_length+index_length)/1048576,1) AS total_mb,
       ROUND(data_free/1048576,1) AS free_hole_mb
FROM information_schema.tables
WHERE table_schema = '<__DB__>' AND table_name IN ('orders','order_items','<__USER_TABLE__>');
-- OS:      df -h
-- 复制:    SHOW REPLICA STATUS\G   （Seconds_Behind_Source 归零）
-- 业务:    抽样查最近订单、登录、对账报表能否正常出数
-- 位点:    SHOW MASTER STATUS;     （记入变更单，与 STEP 1 对应）

/* ===========================================================================
   STEP 7 · 回滚
   =========================================================================== */
-- 可回滚（仅 STEP 3 的 DELETE）：
--   父表先回灌、子表后回灌，顺序与删除时相反，一次一张表
-- INSERT INTO `<__DB__>`.`orders`      SELECT * FROM `archive`.`orders_pre2024_closed_<__YYYYMMDD__>`;
-- INSERT INTO `<__DB__>`.`order_items` SELECT ... （按归档保存的子表数据回灌）
--
-- 不可回滚：DROP PARTITION / DROP TABLE / TRUNCATE
--   退路只有：全备 + binlog PITR 恢复到新实例，或从 STEP 2 归档表重建。
--   这就是 G1、G7 不能打折的原因。
