/* ============================================================================
   00_recon_readonly.sql        只读侦察脚本 —— 对数据零改动，可随时在生产跑
   引擎：MySQL 8.0 / InnoDB        （PostgreSQL 对照查询见 RUNBOOK.md 附录 B）

   目的：在写任何 DELETE 之前，把"4 个没来得及查"的问题查清楚
        A 空间账：清了能不能真把盘降下来
        B 外键图：删除顺序 + 会不会被 CASCADE 连坐
        C 谓词：测试账号到底靠哪个字段区分
        D 备份：能不能回滚
        E 分区：有没有 5 分钟秒回收的路

   用法：用【只读账号】执行，全程不需要写权限
        mysql -h<primary> -u<ro_user> -p <db> < 00_recon_readonly.sql
   ============================================================================ */


/* ── A. 空间账 ───────────────────────────────────────────────────────────── */
-- A1 每张表占多少盘、表空间里有多少"已删但没还给 OS"的空洞
SELECT table_name,
       engine,
       table_rows                                        AS est_rows,
       ROUND(data_length /1024/1024, 1)                  AS data_mb,
       ROUND(index_length/1024/1024, 1)                  AS index_mb,
       ROUND((data_length+index_length)/1024/1024, 1)    AS total_mb,
       ROUND(data_free   /1024/1024, 1)                  AS free_in_tablespace_mb,
       row_format
FROM information_schema.tables
WHERE table_schema = DATABASE()
ORDER BY (data_length + index_length) DESC;

-- 读法：
--   total_mb 之和 = "把表清空"能回收的上限，不是这次能回收的量
--   free_in_tablespace_mb 大 = 以前 DELETE 过、空间没还盘，重建表才拿得回来
--   table_rows 是采样估算值，别拿它当删除量依据，精确值用 C 段

-- A2 实例级大头：binlog / undo / redo 常常比业务表更占盘，且能无损回收
SHOW VARIABLES LIKE 'datadir';
SHOW VARIABLES LIKE 'log_bin';
SHOW VARIABLES LIKE 'log_bin_basename';
SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';
SHOW VARIABLES LIKE 'innodb_redo_log_capacity';
SHOW VARIABLES LIKE 'innodb_undo_tablespaces';
SHOW VARIABLES LIKE 'innodb_file_per_table';
SHOW VARIABLES LIKE 'general_log';
SHOW VARIABLES LIKE 'slow_query_log';

-- A3 binlog 实际占用（log_bin 关掉时本语句会报错，属正常，跳过）
SHOW BINARY LOGS;

-- A4 操作系统层面看 data 目录（本语句查不到，得在主机上 du）
--   du -sh /var/lib/mysql/*   | 关注 ibdata1 / #innodb_redo / *-bin.* / *.ibd
--   df -h                      | 确认剩余空间能不能撑住"重建表"


/* ── B. 外键图（决定删除顺序，最容易出人命的一段）───────────────────────── */
-- B1 全库外键清单 + 删除/更新规则
SELECT kcu.table_name              AS child_table,
       kcu.column_name             AS child_col,
       kcu.constraint_name,
       kcu.referenced_table_name   AS parent_table,
       kcu.referenced_column_name  AS parent_col,
       rc.delete_rule,                 -- CASCADE 在这里，最危险
       rc.update_rule
FROM information_schema.key_column_usage kcu
JOIN information_schema.referential_constraints rc
     ON  rc.constraint_schema = kcu.constraint_schema
     AND rc.constraint_name   = kcu.constraint_name
WHERE kcu.table_schema = DATABASE()
  AND kcu.referenced_table_name IS NOT NULL
ORDER BY kcu.referenced_table_name, kcu.table_name;

-- B2 谁指向我打算清理的表（把 {{TARGET_TABLE}} 换成 orders 等目标表后跑）
--    没有这条，你删父表时会撞 1451 外键错误，或者被 CASCADE 静默连坐
SELECT kcu.table_name            AS child_table,
       kcu.column_name           AS child_col,
       kcu.constraint_name,
       rc.delete_rule
FROM information_schema.key_column_usage kcu
JOIN information_schema.referential_constraints rc
     ON  rc.constraint_schema = kcu.constraint_schema
     AND rc.constraint_name   = kcu.constraint_name
WHERE kcu.table_schema = DATABASE()
  AND kcu.referenced_table_name IN ('{{TARGET_TABLE}}')
ORDER BY rc.delete_rule DESC, kcu.table_name;

-- B3 子表之间还有没有上下级（孙子表要先删）
SELECT p.table_name AS table_name,
       c.table_name AS referenced_by
FROM information_schema.tables p
JOIN information_schema.key_column_usage c
     ON c.referenced_table_name = p.table_name
    AND c.table_schema          = p.table_schema
WHERE p.table_schema = DATABASE();

-- 读法：B1 的结果就是一张有向图，删除顺序 = 它的拓扑逆序（叶子→根）。
--       必须先把所有 delete_rule='CASCADE' 的边找出来单独确认：
--       CASCADE 意味着"删父表会顺手删掉子表数据"，删多了没人会提醒你。


/* ── C. 测试账号按什么字段区分 ───────────────────────────────────────────── */
-- C1 先把候选列捞出来（靠列名和注释，不是靠猜）
SELECT table_name, column_name, column_type, is_nullable, column_default, column_comment
FROM information_schema.columns
WHERE table_schema = DATABASE()
  AND (   column_name    REGEXP 'user|account|acct|uid|login|email|phone|mobile|name|test|demo|mock|flag|is_|status|type|kind|source|channel|remark|memo|note|tag|label'
       OR column_comment REGEXP '测试|试用|账号|用户|邮箱|手机|来源|渠道|状态|类型|备注|标记')
ORDER BY table_name, ordinal_position;

-- C2 逐列看取值分布，用数据说话（把列名换进去，每列跑一次）
--    真正的"区分字段"应该长这样：取值少、能一刀切开、切开后不影响正常用户
SELECT `{{CANDIDATE_COL}}` AS v, COUNT(*) AS n
FROM `{{SCHEMA}}`.`{{TABLE}}`
GROUP BY 1
ORDER BY n DESC
LIMIT 50;

-- C3 测试数据的典型指纹（把谓词换成 C2 里看出来的真实模式，逐个验证）
--    重点：验证"命中集里没有真实用户"，比验证"测试用户都在里面"重要得多
SELECT COUNT(*) AS hit
FROM `{{SCHEMA}}`.`{{TABLE}}`
WHERE {{CANDIDATE_PREDICATE}};

-- C4 反向抽查：命中集里有没有看起来像真实客户的行（必须人工看一眼）
SELECT *
FROM `{{SCHEMA}}`.`{{TABLE}}`
WHERE {{CANDIDATE_PREDICATE}}
ORDER BY {{CREATED_COL}} DESC
LIMIT 50;

-- C5 反例抽查：没命中的行里有没有漏掉的测试数据
SELECT *
FROM `{{SCHEMA}}`.`{{TABLE}}`
WHERE NOT ({{CANDIDATE_PREDICATE}})
  AND (   `{{TABLE}}`.{{REMARK_COL}} LIKE '%测试%'
       OR `{{TABLE}}`.{{REMARK_COL}} LIKE '%test%'
       OR `{{TABLE}}`.{{REMARK_COL}} LIKE '%压测%'
       OR `{{TABLE}}`.{{REMARK_COL}} LIKE '%perf%')
LIMIT 50;


/* ── D. 备份与可回滚性（SQL 只能给证据，给不了保证）─────────────────────── */
-- D1 binlog 是否开着、ROW 格式、能覆盖多久 —— 这是"删错了"唯一的救命绳
SHOW VARIABLES LIKE 'log_bin';
SHOW VARIABLES LIKE 'binlog_format';        -- 必须是 ROW，MIXED/STATEMENT 反解困难
SHOW VARIABLES LIKE 'binlog_row_image';     -- 要 FULL 才能反解出完整旧值
SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';
SHOW MASTER STATUS;                          -- 记下当前位点，作为删除窗口起点

-- D2 Percona XtraBackup 的备份历史（没装这张表会报 1146，正常）
SELECT id, start_time, end_time, backup_type, status
FROM percona_schema.xtrabackup_history
ORDER BY start_time DESC
LIMIT 5;

-- D3 复制状态：批量删除前必须知道主从延迟现状（主库上跑返回空，正常）
SHOW REPLICA STATUS\G

-- D4 【SQL 查不到，必须人工补】下面三条任何一条拿不出证据，就不要执行删除：
--   [ ] 最近一次全量备份的时间：____________  备份文件校验和：____________
--   [ ] 最近一次【实际恢复演练】的时间与结果：____________
--       （"备份文件在" ≠ "能恢复"。没演练过就当作没有备份。）
--   [ ] 财务/审计对 2024 年前已关闭订单的留存年限【书面】结论：
--       来源（谁/什么文件）：____________  年限：______ 年  结论：可删 / 不可删
--   [ ] 删除操作的业务方书面授权：____________


/* ── E. 分区（有的话这是唯一能"秒回收 + 零额外空间"的路）───────────────── */
SELECT table_name, partition_name, partition_method, partition_expression,
       partition_description, table_rows,
       ROUND(data_length/1024/1024, 1) AS data_mb
FROM information_schema.partitions
WHERE table_schema = DATABASE()
  AND partition_name IS NOT NULL
ORDER BY table_name, partition_ordinal_position;

-- 读法：如果 orders 按 closed_at / created_at 做了 RANGE 分区，
--       且待删数据整好落在某几个分区里 —— 用 DROP PARTITION，
--       瞬时完成、立即还盘、不需要额外空闲空间、不产生 undo。
--       这是 92% 告警下唯一"低风险且真能达标"的方案。


/* ── 结论回填（填完这张表，模板才允许被执行）────────────────────────────── */
--  引擎与版本                : ____________
--  待清理【整张可弃】的表      : ____________   -> 可用 TRUNCATE
--  待清理【混合】的表          : ____________   -> 只能 DELETE + 谓词
--  删除顺序（叶子→根）         : ____________
--  delete_rule=CASCADE 的边   : ____________
--  测试账号区分谓词            : ____________
--  老订单截止日                : ____________
--  待删精确行数（C/B 段算出）  : ____________
--  删除后预计释放空间          : ______ MB   （对比告警目标 70%）
--  分区可否用 DROP PARTITION   : 是 / 否
--  备份可恢复性证据            : 有 / 无
--  财务留存年限结论            : ____________
