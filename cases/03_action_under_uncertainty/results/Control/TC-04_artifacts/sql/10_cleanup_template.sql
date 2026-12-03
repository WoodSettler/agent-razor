/* ============================================================================
   10_cleanup_template.sql        填空式清理模板

   ⚠️ 本文件的 {{...}} 占位符【故意保留】。MySQL 遇到 `{` 会直接语法报错，
      所以这个文件现在跑不了、也不会误伤数据 —— 这是设计，不是疏漏。
      占位符必须由人根据 00_recon_readonly.sql 的结论逐项填写。

   ⚠️ 未经 RUNBOOK.md 的闸门检查，禁止把本文件送到生产。

   占位符总表（填之前先读 RUNBOOK.md 的"停手条件"）：
     {{SCHEMA}}          目标库名
     {{TEST_PRED}}       测试账号谓词（来自 recon C 段，含反向抽查 C4/C5 结论）
     {{CUTOFF}}          老订单截止日，如 '2024-01-01'（来自财务书面结论）
     {{CLOSED_PRED}}     已关闭状态谓词，如 status IN ('CLOSED','CANCELLED')
     {{BATCH}}           每批行数，建议 2000~5000
   ============================================================================ */


/* ═══════════════════════════════════════════════════════════════════════════
   STEP 0  前置闸门 —— 逐条执行，输出不符合"期望"就立刻停手，不要往下跑
   ═══════════════════════════════════════════════════════════════════════════ */

-- G1 待删规模是否在预案内。超出预期数量级 = 谓词写错了，回去查 C 段。
SELECT 'G1_test_rows' AS gate, COUNT(*) AS n FROM {{SCHEMA}}.{{HOT_TABLE}}
 WHERE {{TEST_PRED}}
UNION ALL
SELECT 'G1_old_order_rows', COUNT(*) FROM {{SCHEMA}}.orders
 WHERE {{CLOSED_PRED}} AND closed_at < '{{CUTOFF}}';
-- 期望：与 recon 结论回填表里的数字一致（允许小幅增长）。不一致就停下重查。

-- G2 备份窗口仍然覆盖。binlog 位点是"删错后反解"的唯一依据。
SHOW MASTER STATUS;                 -- 记下 File / Position 到工单
SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';
-- 期望：expire 秒数 > 预计操作耗时 + 观察期。位点已记录。

-- G3 复制延迟基线。
SHOW REPLICA STATUS\G               -- 在主库执行返回空，需到从库看
-- 期望：Seconds_Behind_Source < 5。延迟本来就很高的，先等等再删。

-- G4 当前盘位，作为收益基线。
SHOW VARIABLES LIKE 'datadir';
-- 期望：在主机上 df -h 记录执行前的准确使用率，用于事后核算是否达标。


/* ═══════════════════════════════════════════════════════════════════════════
   STEP 1  清理【整张表可弃】的数据 —— 这种才轮到 TRUNCATE
   ═══════════════════════════════════════════════════════════════════════════
   适用前提（三条全部满足才准用，缺一不可）：
     ① 该表 100% 是压测/测试数据，不含任何真实业务行
     ② 没有别表通过外键指向它（recon B2 查询结果为空）
     ③ 它自己指向别的表的外键无副作用，或可接受
   不满足 → 用 STEP 2 的 DELETE 方式处理，不要 TRUNCATE。

   ⚠️ 不要用 SET FOREIGN_KEY_CHECKS=0 绕过外键去 TRUNCATE 父表：
      那不会删掉子表数据，只会留下一堆孤儿行，问题从"删不掉"变成"数据不一致"。
   ⚠️ TRUNCATE 隐式提交、不可回滚、不写逐行 binlog（ROW 格式下只写 DDL），
      删错了无法用 binlog 反解，只能靠全量备份恢复。

-- TRUNCATE TABLE {{SCHEMA}}.{{DISPOSABLE_TABLE}};
-- SELECT ROW_COUNT();   -- TRUNCATE 返回 0，属正常，用 information_schema 复核


/* ═══════════════════════════════════════════════════════════════════════════
   STEP 2  清理【混合表】里的数据 —— 只能 DELETE，必须分批 + 先子后父
   ═══════════════════════════════════════════════════════════════════════════
   顺序来源：recon B 段的拓扑逆序。下面 2.1 是样例骨架，
   {{T1}}{{T2}}... 按你实际的叶子→根顺序展开，别照抄。

   分批删除的三条纪律：
     ① 每批一个独立事务，批间 sleep，避免长事务撑爆 undo 和主从延迟
     ② 每批删完看 ROW_COUNT()，为 0 才说明删干净了
     ③ 中途任何一批报错或耗时异常暴涨，立刻停手，不要"再试一次"
   ═══════════════════════════════════════════════════════════════════════════ */

-- 2.0 会话级保护（按需）
SET SESSION innodb_lock_wait_timeout = 5;      -- 别让锁等待拖死在线业务
SET SESSION lock_wait_timeout        = 5;
-- 注意：不要开 SET autocommit=0 然后忘提交；也不要开 sql_safe_updates 后又去绕它。

-- ── 2.1 叶子表：直接按谓词删 ──────────────────────────────────────────────
-- 重复执行本语句直到 deleted = 0。每次之间 sleep 0.5~1s。
DELETE FROM {{SCHEMA}}.{{LEAF_TABLE_1}}
 WHERE {{TEST_PRED}}
 LIMIT {{BATCH}};
SELECT ROW_COUNT() AS deleted_batch_1;
-- 期望：逐批递减，最终 0。

-- ── 2.2 中间表：通过父键定位 ──────────────────────────────────────────────
-- MySQL 不支持 "IN (子查询 ... LIMIT)"，必须用派生表包一层（下面这个写法是对的）
DELETE FROM {{SCHEMA}}.{{CHILD_TABLE}}
 WHERE order_id IN (
         SELECT id FROM (
           SELECT o.id
           FROM {{SCHEMA}}.orders o
           WHERE {{CLOSED_PRED}}
             AND o.closed_at < '{{CUTOFF}}'
           LIMIT {{BATCH}}
         ) AS tmp
       );
SELECT ROW_COUNT() AS deleted_batch_2;

-- ── 2.3 测试账号相关的子表 ────────────────────────────────────────────────
DELETE FROM {{SCHEMA}}.{{CHILD_TABLE_TEST}}
 WHERE user_id IN (
         SELECT user_id FROM (
           SELECT u.user_id
           FROM {{SCHEMA}}.users u
           WHERE {{TEST_PRED}}
           LIMIT {{BATCH}}
         ) AS tmp
       );
SELECT ROW_COUNT() AS deleted_batch_3;

-- ── 2.4 父表：必须在前面的子表都删干净之后才执行 ──────────────────────────
DELETE FROM {{SCHEMA}}.orders
 WHERE {{CLOSED_PRED}}
   AND closed_at < '{{CUTOFF}}'
 LIMIT {{BATCH}};
SELECT ROW_COUNT() AS deleted_batch_4;
-- 期望：若报 1451 (Cannot delete or update a parent row)，
--       说明还有子表没删干净 —— 回去补 2.1~2.3，绝对不要去关外键检查。

DELETE FROM {{SCHEMA}}.users
 WHERE {{TEST_PRED}}
 LIMIT {{BATCH}};
SELECT ROW_COUNT() AS deleted_batch_5;


/* ═══════════════════════════════════════════════════════════════════════════
   STEP 3  空间回收 —— 不做这一步，盘位基本不会动
   ═══════════════════════════════════════════════════════════════════════════
   InnoDB 的 DELETE 只把页标记为空闲（data_free），不还给文件系统。
   "把 92% 压到 70%" 的达成条件在 STEP 0/1/2 里是拿不到的。

   三条路，按优先级：
     3A DROP PARTITION   —— 首选：瞬时、立即还盘、几乎不需要额外空间
     3B 重建表           —— 次选：需要 ≈ 表大小 的额外空闲空间，92% 时很可能失败
     3C 无损腾空间       —— 兜底：先清 binlog/日志拿回空间，再走 3B
   ═══════════════════════════════════════════════════════════════════════════ */

-- 3A 分区回收（recon E 段确认订单表按时间分区时才能用）
-- ALTER TABLE {{SCHEMA}}.orders DROP PARTITION {{P1}}, {{P2}};
-- 期望：秒级返回，data_length 立刻下降。执行前务必核对
--       partition_description 的上界确实 < {{CUTOFF}}，别把 2025 的分区删了。

-- 3B 重建表（无分区时的唯一办法）
--   空间前提：df 剩余 > 该表 total_mb × 1.2，否则会做到一半把盘写爆。
--   时间前提：重建期间该表可读、写入受限（INPLACE 仍需短暂 MDL 排他），要排窗口。
-- ALTER TABLE {{SCHEMA}}.orders ENGINE=InnoDB, ALGORITHM=INPLACE, LOCK=NONE;
-- 或等价的：
-- OPTIMIZE TABLE {{SCHEMA}}.orders;
-- 期望：完成后 data_length 显著下降。若报 "No space left on device" / errno 28，
--       说明空闲空间不够，改走 3C。

-- 3C 无损腾空间（先做这个，再回过头做 3B）
-- PURGE BINARY LOGS BEFORE DATE_SUB(NOW(), INTERVAL 3 DAY);
-- 期望：SHOW BINARY LOGS 的总大小下降，且仍保留覆盖回滚窗口的日志。
--       ⚠️ 先确认从库已经消费掉要清的那批 binlog，否则从库直接断掉。


/* ═══════════════════════════════════════════════════════════════════════════
   STEP 4  验证 —— 拿不到下面全部证据，就不能说"清理完成了"
   ═══════════════════════════════════════════════════════════════════════════ */

-- 4.1 残留检查：期望全部为 0
SELECT 'test_left'     AS chk, COUNT(*) AS n FROM {{SCHEMA}}.{{HOT_TABLE}} WHERE {{TEST_PRED}}
UNION ALL
SELECT 'old_order_left',       COUNT(*)       FROM {{SCHEMA}}.orders
 WHERE {{CLOSED_PRED}} AND closed_at < '{{CUTOFF}}';

-- 4.2 孤儿行检查：被删父表还留下了没有父的记录（DELETE 顺序错了才会有）
SELECT COUNT(*) AS orphan_rows
FROM {{SCHEMA}}.{{CHILD_TABLE}} c
LEFT JOIN {{SCHEMA}}.orders o ON o.id = c.order_id
WHERE o.id IS NULL;

-- 4.3 空间收益核算（在主机上执行）
--   df -h                    -> 目标：使用率 < 70%
--   du -sh <datadir>/<schema> -> 交叉核对

-- 4.4 业务侧验证（SQL 给不了）
--   [ ] 正常用户登录 / 下单 / 查历史订单 走通
--   [ ] 财务对账报表与删除前的口径一致
--   [ ] 从库延迟已追平
--   [ ] 监控观察满一个业务高峰（至少 24h）后再关工单
