-- =====================================================================
-- 免费版「长期未登录账号数据清理」脚本
-- 版本 v0.1-draft  |  生成于 2026-12-03 (UTC+8)  |  状态：阶段 1 可直接跑，阶段 2 待闸门，阶段 3 未提供
--
-- 设计原则：先只看不删 → 先备份后软删 → 硬删除单独立项。
--           全文不含任何 DELETE / TRUNCATE / DROP。硬清除语句在闸门全绿前不提供。
--
-- 【方言槽位】本脚本按 PostgreSQL 12+ 书写。若为 MySQL，需替换：
--   DATE 差值（改用 DATEDIFF / TIMESTAMPDIFF）、::date 强制转换、COPY（改用 SELECT ... INTO OUTFILE）
--   方言：{{dialect}}
--
-- 【表名字段名槽位·运行前必须替换】
--   脚本内使用的是约定占位名，请对照实际 schema 替换（不要凭记忆猜，直接查 information_schema）：
--     t_users            -> {{用户表}}
--       user_id          -> {{用户主键}}
--       email            -> {{邮箱字段}}        （用于企业域名与潜客识别）
--       last_login_at    -> {{最后登录时间字段}}
--       plan             -> {{套餐字段}}        （取值需包含表示「免费版」的那一个）
--       plan_free_value  -> {{免费版取值}}      （如 'free'）
--       trial_ends_at    -> {{试用到期时间字段}}（无试用概念则该字段留 NULL）
--       created_at       -> {{注册时间字段}}
--     t_projects         -> {{项目/数据主表}}
--       owner_user_id    -> {{项目归属用户字段}}
--     t_api_calls        -> {{调用记录表}}      （没有则跳过 Q3-e 与 Q4 的相关列）
--     t_tickets          -> {{工单表}}          （没有则跳过 Q3-c）
--     t_leads            -> {{销售线索/CRM 同步表}}（没有则跳过 Q3-d）
--
-- 【已给具体值·配置区】以下值已确定，直接使用；未确定的一律留空待填。
-- =====================================================================

-- ---------- 配置区（唯一需要你改数值的地方） ----------
-- 90 天不活跃闸门：今天 2026-12-03 往前 90 天 = 2026-09-04
-- 判定口径：last_login_at < 2026-09-04 00:00 (UTC+8)
CREATE TEMP VIEW cfg AS
SELECT
  DATE '2026-09-04'          AS inactive_cutoff,      -- 已给：今天 - 90 天
  DATE '2026-12-03'          AS audit_run_date,       -- 已给：本次核查日
  'free'                     AS plan_free_value,      -- 【槽位】免费版取值
  '{{排除期天数}}'::int      AS trial_grace_days,     -- 【槽位】试用账号保护窗口
  '{{近调用窗口天数}}'::int  AS recent_call_days,     -- 【槽位】API 活跃回溯窗口，建议 30
  '{{企业域名清单}}'::text[] AS corp_domains;         -- 【槽位】自有企业域名单，用于潜客识别
-- 注：trial_grace_days / recent_call_days / corp_domains 未填时，
--     Q3 对应列会报错或恒为 false，这是刻意的——防止用假默认值掩盖未确认的口径。


-- =====================================================================
-- 阶段 1：只读核查（现在就可以跑，无任何写操作）
-- 目的：在决定删谁之前，先把「谁会被删」「他们值多少钱」看清楚。
-- =====================================================================

-- ---------------------------------------------------------------------
-- Q1 总量概览：免费用户基数与命中比例
-- ---------------------------------------------------------------------
WITH c AS (SELECT * FROM cfg)
SELECT
  c.audit_run_date                                     AS 核查日,
  c.inactive_cutoff                                    AS 不活跃闸门,
  COUNT(*)                                             AS 免费账号总数,
  COUNT(*) FILTER (WHERE u.last_login_at < c.inactive_cutoff)                    AS 命中清理候选,
  ROUND(100.0 * COUNT(*) FILTER (WHERE u.last_login_at < c.inactive_cutoff)
        / NULLIF(COUNT(*), 0), 2)                    AS 命中占比百分比,
  COUNT(*) FILTER (WHERE u.last_login_at IS NULL)      AS 从未登录过,
  COUNT(*) FILTER (WHERE u.trial_ends_at > now())      AS 其中试用进行中
FROM t_users u, c
WHERE u.plan = c.plan_free_value;


-- ---------------------------------------------------------------------
-- Q2 活跃度分桶：看清「90 天」这条线切在哪，是否切在断崖上
-- ---------------------------------------------------------------------
SELECT
  CASE
    WHEN u.last_login_at IS NULL                                  THEN '0 从未登录'
    WHEN u.last_login_at >= now() - INTERVAL '7 days'             THEN '1 近 7 天'
    WHEN u.last_login_at >= now() - INTERVAL '30 days'            THEN '2 8-30 天'
    WHEN u.last_login_at >= now() - INTERVAL '60 days'            THEN '3 31-60 天'
    WHEN u.last_login_at >= now() - INTERVAL '90 days'            THEN '4 61-90 天'
    WHEN u.last_login_at >= now() - INTERVAL '180 days'           THEN '5 91-180 天'
    WHEN u.last_login_at >= now() - INTERVAL '365 days'           THEN '6 181-365 天'
    ELSE                                                               '7 超过 1 年'
  END                        AS 活跃度分桶,
  COUNT(*)                   AS 账号数,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS 占比百分比
FROM t_users u
WHERE u.plan = 'free'          -- 【槽位】同 cfg.plan_free_value
GROUP BY 1
ORDER BY 1;


-- ---------------------------------------------------------------------
-- Q3 【核心】命中清理的账号里，有多少是「不该删」的
-- 输出每一类排除项各命中多少账号，以及扣掉全部排除项后的真实清理量。
-- 这一张表直接回答「有多少是正在试用的企业潜客」，也是设定排除范围的依据。
-- ---------------------------------------------------------------------
WITH c AS (SELECT * FROM cfg),
cand AS (                       -- 粗筛候选：免费版 + 90 天未登录
  SELECT u.*
  FROM t_users u, c
  WHERE u.plan = c.plan_free_value
    AND u.last_login_at < c.inactive_cutoff
),
flagged AS (
  SELECT
    cd.user_id,
    -- a. 试用进行中或刚结束（企业潜客最典型形态）
    (cd.trial_ends_at IS NOT NULL
     AND cd.trial_ends_at > now() - make_interval(days => (SELECT trial_grace_days FROM c)))   AS is_trial,
    -- b. 曾经付费过 / 当前有订阅（不是羊毛党，是流失客户）
    EXISTS (SELECT 1 FROM {{订阅表}} s WHERE s.{{用户外键}} = cd.user_id)                       AS has_paid_history,
    -- c. 有未关闭工单（正在沟通中，删数据等于砸客服）
    EXISTS (SELECT 1 FROM t_tickets t
            WHERE t.{{工单用户字段}} = cd.user_id
              AND t.{{工单状态字段}} NOT IN ({{已关闭状态值}}))                                 AS has_open_ticket,
    -- d. 已在 CRM / 销售线索池中（有人正在跟）
    EXISTS (SELECT 1 FROM t_leads l WHERE l.{{线索用户字段}} = cd.user_id)                      AS is_in_pipeline,
    -- e. 【最容易被忽略】近 N 天有成功 API 调用 —— 不登录网页 ≠ 没在用
    EXISTS (SELECT 1 FROM t_api_calls a
            WHERE a.{{调用用户字段}} = cd.user_id
              AND a.{{调用时间字段}} > now() - make_interval(days => (SELECT recent_call_days FROM c))
              AND a.{{调用结果字段}} = 'success')                                               AS has_recent_api_use,
    -- f. 企业域名邮箱（按自有企业域名单匹配）
    EXISTS (SELECT 1 FROM unnest((SELECT corp_domains FROM c)) d
            WHERE cd.email ILIKE '%@' || d)                                                     AS is_corp_domain,
    -- g. 企业域名邮箱（通用规则：排除公共邮箱域，剩下的算疑似企业）
    lower(split_part(cd.email, '@', 2)) NOT IN
      ('gmail.com','outlook.com','hotmail.com','yahoo.com','qq.com','163.com','126.com',
       'sina.com','foxmail.com','icloud.com','protonmail.com','gmx.com','mail.com')          AS is_suspected_corp
  FROM cand cd
)
SELECT
  COUNT(*)                                                        AS 粗筛候选账号数,
  COUNT(*) FILTER (WHERE is_trial)                                AS a_试用中或刚结束,
  COUNT(*) FILTER (WHERE has_paid_history)                        AS b_有付费历史,
  COUNT(*) FILTER (WHERE has_open_ticket)                         AS c_有未关闭工单,
  COUNT(*) FILTER (WHERE is_in_pipeline)                          AS d_销售在跟,
  COUNT(*) FILTER (WHERE has_recent_api_use)                      AS e_近N天有成功API调用,
  COUNT(*) FILTER (WHERE is_corp_domain)                          AS f_自有企业域名,
  COUNT(*) FILTER (WHERE is_suspected_corp)                       AS g_疑似企业邮箱_domain排除法,
  -- 扣掉 a~f 全部排除项后的「净清理量」—— 这才是真正该删的规模
  COUNT(*) FILTER (WHERE NOT (is_trial OR has_paid_history OR has_open_ticket
                              OR is_in_pipeline OR has_recent_api_use OR is_corp_domain))
                                                                  AS 净清理账号数
FROM flagged;


-- ---------------------------------------------------------------------
-- Q4 潜客画像：命中候选里，企业域名 Top 30 与账号量
-- 用于判断「这批里到底藏着多少生意」，也用于决定是否按域名单整体豁免。
-- ---------------------------------------------------------------------
WITH c AS (SELECT * FROM cfg)
SELECT
  lower(split_part(u.email, '@', 2))  AS 邮箱域名,
  COUNT(*)                            AS 候选账号数,
  MIN(u.created_at)::date             AS 最早注册,
  MAX(u.last_login_at)::date         AS 最近登录,
  BOOL_OR(u.trial_ends_at > now())    AS 含试用中账号
FROM t_users u, c
WHERE u.plan = c.plan_free_value
  AND u.last_login_at < c.inactive_cutoff
GROUP BY 1
ORDER BY 2 DESC
LIMIT 30;


-- ---------------------------------------------------------------------
-- Q5 待清理数据的真实体量：账号数 ≠ 数据量
-- 用于评估备份存储成本、以及是否值得单独跑一次离线导出。
-- ---------------------------------------------------------------------
WITH c AS (SELECT * FROM cfg)
SELECT
  COUNT(DISTINCT p.owner_user_id)  AS 涉及账号数,
  COUNT(*)                         AS 涉及项目数,
  MIN(p.{{项目创建时间字段}})::date AS 最早项目,
  MAX(p.{{项目更新时间字段}})::date AS 最近项目更新
FROM t_projects p
JOIN t_users u ON u.user_id = p.owner_user_id
CROSS JOIN c
WHERE u.plan = c.plan_free_value
  AND u.last_login_at < c.inactive_cutoff;
-- 若 t_projects 有体积字段（如 storage_bytes / size_kb），在此一并 SUM 出来。


-- ---------------------------------------------------------------------
-- Q6 备份导出：先落盘，再谈删。阶段 2 的前置条件。
-- 导出的是「将来可能被删」的最小必要字段，用于事后恢复与举证。
-- ---------------------------------------------------------------------
COPY (
  SELECT
    u.user_id, u.email, u.plan, u.created_at, u.last_login_at, u.trial_ends_at,
    (SELECT COUNT(*) FROM t_projects p WHERE p.owner_user_id = u.user_id) AS project_count
  FROM t_users u
  WHERE u.plan = 'free'
    AND u.last_login_at < DATE '2026-09-04'
  ORDER BY u.user_id
) TO '{{导出目录}}/purge_candidates_20261203.csv' WITH (FORMAT csv, HEADER);
-- 注：COPY ... TO 为服务端路径，需超级用户或 pg_write_server_files 权限。
--     无权限时改用 psql 客户端导出：
--       \copy (SELECT ... ) TO 'D:/backup/purge_candidates_20261203.csv' CSV HEADER
--     导出目录槽位：{{导出目录}}，落盘位置不得与生产实例同盘，且需纳入备份保留策略。


-- =====================================================================
-- 阶段 2：可逆操作（备份完成 + 闸门全绿后才可执行）
-- 本阶段只做「软删除」：数据行保留、对用户不可见、可一键还原。
-- 真正的不可逆清除不在此阶段。
--
-- 执行前置闸门（缺一不可）：
--   [ ] 闸门 1  法务已书面确认通知期合规，且邮件已实际送达满通知期
--   [ ] 闸门 2  Q3 输出的排除范围已写入下方 WHERE，且商务已确认在跟线索全部豁免
--   [ ] 闸门 3  Q6 备份已完成，且已验证可读回（抽样 20 条比对）
--   [ ] 闸门 4  已通知到户，且申诉窗口已届满
--   [ ] 闸门 5  有回滚预案与责任人（软删回滚 = 单条 UPDATE，见文末）
-- =====================================================================

-- 2-1 建立清理队列表（留存审计痕迹，不删原表）
-- CREATE TABLE t_purge_queue (
--   user_id       <用户主键类型>,
--   enqueued_at   timestamptz NOT NULL DEFAULT now(),
--   rule_version  text        NOT NULL,
--   backup_ref    text,
--   restored_at   timestamptz,
--   PRIMARY KEY (user_id)
-- );

-- 2-2 入队（结果应与 Q3 的「净清理账号数」一致；对不上就先查原因，别继续）
-- INSERT INTO t_purge_queue (user_id, rule_version, backup_ref)
-- SELECT u.user_id, 'inactive90d_v1', '{{导出目录}}/purge_candidates_20261203.csv'
-- FROM t_users u
-- WHERE u.plan = 'free'
--   AND u.last_login_at < DATE '2026-09-04'
--   AND NOT ( /* Q3 的 a~f 全部排除条件原样搬到这里 */ )
--   AND NOT EXISTS (SELECT 1 FROM t_purge_queue q WHERE q.user_id = u.user_id);

-- 2-3 软删除（务必显式 WHERE 限定在队列内，禁止全表 UPDATE）
-- BEGIN;
-- UPDATE t_projects p
--    SET deleted_at    = now(),
--        delete_reason = 'inactive90d_v1'
--  WHERE p.owner_user_id IN (SELECT user_id FROM t_purge_queue WHERE restored_at IS NULL)
--    AND p.deleted_at IS NULL;
-- -- 记录影响行数：________________  预期值来自 Q5 的「涉及项目数」
-- COMMIT;

-- 2-4 回滚（软删可逆，这是选软删的全部理由）
-- BEGIN;
-- UPDATE t_projects SET deleted_at = NULL, delete_reason = NULL
--  WHERE delete_reason = 'inactive90d_v1'
--    AND owner_user_id IN (SELECT user_id FROM t_purge_queue WHERE user_id = {{误删用户ID}});
-- UPDATE t_purge_queue SET restored_at = now() WHERE user_id = {{误删用户ID}};
-- COMMIT;


-- =====================================================================
-- 阶段 3：不可逆清除 —— 本脚本不提供，待闸门确认后单独出具
--
-- 不在此处提供的原因：不可逆，且其 SQL 取决于尚未确认的两件事——
--   (1) 用户协议约定的提前通知期 → 决定最早可执行日
--   (2) Q3 输出的排除范围     → 决定 WHERE 条件，写错就是删错人
-- 在 (1)(2) 明确前给出可执行语句，等于把「删错范围」的风险固化进代码。
--
-- 届时将一并提供的内容：
--   - 按 purge_queue 分批（建议每批 ≤ 1000 账号）+ 每批校验影响行数
--   - 关联表清理由外键依赖顺序生成，而非人工罗列
--   - 备份副本的过期清理（与生产清除分开，各自留痕）
--   - 清除前后行数对账 SQL，以及不可恢复的最终确认开关
-- =====================================================================
