/* =============================================================================
   01_reclaim_safe_mysql.sql  ·  零数据损失压降
   本文件不删除任何业务数据行。先跑这里，很可能 92% → 70% 已经达成。
   若这一步就达标 —— 后面的破坏性脚本一个字都不要执行。

   执行顺序严格按 1 → 2 → 3，每步之间用 df -h 观察效果。
   ============================================================================= */

/* ---------------------------------------------------------------------------
   1. 日志文件（通常收益最大、风险最低）
   --------------------------------------------------------------------------- */

-- 1.0 先看清有什么、多大、保留策略
SHOW BINARY LOGS;
SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';
SHOW VARIABLES LIKE 'log_bin%';
SELECT @@slow_query_log, @@slow_query_log_file, @@general_log, @@general_log_file;

-- 1.1 通用日志 / 慢日志：线上长期开着的话，常见几十 GB
--     注意：SET GLOBAL ... = OFF 只是停写；文件本身要在 OS 层处理
SET GLOBAL general_log   = OFF;   -- 若本来就是 OFF，跳过
SET GLOBAL slow_query_log = OFF;  -- 确认性能排查不需要后，可改回 ON 并调小 long_query_time

-- OS 层（在 SSH 会话，不在 mysql 客户端里）：
--   mv /var/lib/mysql/<host>.log /backup/oldlogs/<host>.log.$(date +%F)   # 或直接 rm
--   mysqladmin -uroot -p flush-logs
-- 文件被 mv 后，FLUSH LOGS 会让 MySQL 重新创建新文件；旧文件再由你决定删不删。

-- 1.2 binlog 清理（收益常常最大，但会缩短 PITR 窗口 → 需先确认没有依赖）
--     前提：G1 全备已验证可恢复 + 无延迟复制/CDC 消费方依赖这些位点
-- 生成候选（只查询，不执行）
SELECT log_name, file_size/1048576 AS mb
FROM performance_schema.log_status;   -- 也可直接读 SHOW BINARY LOGS 的输出

-- 保留最近 <__KEEP_HOURS__> 小时：
-- PURGE BINARY LOGS BEFORE DATE_SUB(NOW(), INTERVAL <__KEEP_HOURS__> HOUR);
-- 或保留到某个文件为止（更可控，按 SHOW BINARY LOGS 的输出选）：
-- PURGE BINARY LOGS TO '<__KEEP_FROM_FILE__>';

-- 1.3 relay log（仅从库）
-- RESET REPLICA ALL;  -- 会删除 relay log 并清空复制配置。只有在决定重建复制时才用

/* ---------------------------------------------------------------------------
   2. 回收表内空洞（不删任何一行）
   DELETE 过的表会留下 data_free 空洞，OPTIMIZE 可归还给 OS
   --------------------------------------------------------------------------- */

-- 2.1 生成候选清单：只挑空洞 > 1GB 的表
SELECT CONCAT('OPTIMIZE TABLE `', table_schema, '`.`', table_name, '`;') AS stmt,
       ROUND(data_free/1048576, 1)                        AS free_hole_mb,
       ROUND((data_length+index_length)/1048576, 1)       AS total_mb,
       engine, table_rows
FROM information_schema.tables
WHERE table_schema = COALESCE(NULLIF('<__DB__>','<__DB__>'), DATABASE())
  AND data_free > 1024*1024*1024
ORDER BY data_free DESC;

-- 2.2 【硬性检查，必做】OPTIMIZE 需要约等于表大小的临时空间。
--     逐一核对：total_mb 是否 < 可用磁盘的 50%？
--     df -h <datadir>
--     若最大的表不满足 → 不要 OPTIMIZE 它，走 02 的"重建保留集"方案。
--     否则会把磁盘从 92% 直接顶到 100%，实例锁死。

-- 2.3 确认后逐条执行（低峰期，一次一张表，观察从库延迟）
-- OPTIMIZE TABLE `<__DB__>`.`<__TABLE__>`;

/* ---------------------------------------------------------------------------
   3. 其它零风险/低风险收益点（自查，不含 SQL）
   --------------------------------------------------------------------------- */

-- 3.1 明显可丢的历史残留表（需人工确认，不确认就不要动）
--     名字形如 *_bak_2023* / *_tmp* / *_old* / *_copy* / test_* / *_archive_2022*
SELECT table_schema, table_name,
       ROUND((data_length+index_length)/1048576,1) AS total_mb, create_time
FROM information_schema.tables
WHERE table_schema NOT IN ('mysql','information_schema','performance_schema','sys')
  AND (table_name REGEXP '(_bak|_tmp|_old|_copy|_trash|_delete|^test_|_test$|_backup)')
ORDER BY total_mb DESC;

-- 3.2 这些目录也要在 OS 层看一眼（不在 SQL 里能看到，但经常是大头）：
--     - 旧的全备/增量备份本体（本地留几份？）
--     - tmpdir / /tmp 下的磁盘临时文件、老的 mysqldump 输出
--     - ibdata1 / undo_001..00N（undo 过大说明有长事务）
--       SELECT NAME, ROUND(FILE_SIZE/1048576,1) mb FROM information_schema.innodb_tablespaces;
--     - error log、审计日志
--     - 已删除但仍被进程持有的文件：lsof +L1 | sort -k7 -n | tail

/* ---------------------------------------------------------------------------
   4. 复核
   --------------------------------------------------------------------------- */
-- OS:  df -h
-- DB:  重跑 00_triage 的 A1，确认 total_mb 下降
-- 达标（<70%）→ 停止。不达标 → 带着 00 的输出进入 02 的 gated 流程。
