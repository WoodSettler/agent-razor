-- 销售线索去重与分配：核心数据结构 v0.1
-- 设计原则：
--   1) raw 层不可变、可幂等重放；derived 层每次全量重算（确定性）
--   2) 判重"决策"单独留痕，不只看结果，便于业务回看为什么合并/为什么没合并
--   3) CRM 写入走 outbox，API 未开通期间只累积不外发，开通后换 sink 即可
--   4) 所有人工待办集中到 conflict_queue，不让未定规则卡住主流程

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- 1. 原始层
CREATE TABLE IF NOT EXISTS raw_lead (
    raw_id        INTEGER PRIMARY KEY,
    source_system TEXT NOT NULL,          -- website_form | expo_scan | legacy_crm
    source_file   TEXT NOT NULL,
    source_row    INTEGER NOT NULL,
    row_hash      TEXT NOT NULL,          -- 整行内容哈希，识别真正重复的导出文件
    ingested_at   TEXT NOT NULL,
    payload_json  TEXT NOT NULL,
    UNIQUE (source_file, source_row)      -- 同文件重导不产生重复原始行
);
CREATE INDEX IF NOT EXISTS ix_raw_lead_hash ON raw_lead (row_hash);

-- ------------------------------------------------------- 2. 规范化后的线索
CREATE TABLE IF NOT EXISTS lead (
    lead_id          INTEGER PRIMARY KEY,
    raw_id           INTEGER NOT NULL REFERENCES raw_lead (raw_id),
    company_raw      TEXT,
    company_norm     TEXT,                -- 去法律后缀/标点后的可比较形态
    company_brief    TEXT,                -- 去掉地域前缀的更短形态（弱键）
    contact_raw      TEXT,
    contact_norm     TEXT,
    phone_raw        TEXT,
    phone_e164       TEXT,                -- 归一化成功才有值
    email_raw        TEXT,
    email_norm       TEXT,
    province         TEXT,
    city             TEXT,
    region           TEXT,                -- 路由结果：华东 | 华南 | 华北 | NULL
    region_reason    TEXT,                -- 路由依据，含"映射为草案值"标记
    quality          TEXT NOT NULL,       -- ok | needs_review | rejected
    issues_json      TEXT NOT NULL,       -- 归一化阶段发现的问题清单
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_lead_quality ON lead (quality);
CREATE INDEX IF NOT EXISTS ix_lead_company ON lead (company_norm);

-- ------------------------------------------------------------- 3. 判重键
-- 一条线索可有多个键；strength 决定它能否单独触发自动合并
CREATE TABLE IF NOT EXISTS lead_key (
    lead_id   INTEGER NOT NULL REFERENCES lead (lead_id),
    key_type  TEXT NOT NULL,              -- phone_e164 | email | company_norm | company_brief
    key_value TEXT NOT NULL,
    strength  TEXT NOT NULL,              -- strong | medium | weak
    PRIMARY KEY (lead_id, key_type, key_value)
);
CREATE INDEX IF NOT EXISTS ix_lead_key_lookup ON lead_key (key_type, key_value);

-- ------------------------------------------------- 4. 归并组 + 判重决策留痕
-- 一个 group_id = 一条最终线索（1 条或 N 条原始行归并而来）
CREATE TABLE IF NOT EXISTS merge_group (
    group_id        TEXT PRIMARY KEY,     -- 稳定哈希，重跑不变
    survivor_lead_id INTEGER NOT NULL,
    member_count    INTEGER NOT NULL,
    rule_ids        TEXT NOT NULL,        -- 触发归并的规则编号，如 "R1,R2"
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dedupe_decision (
    decision_id     INTEGER PRIMARY KEY,
    group_id        TEXT NOT NULL,
    rule_id         TEXT,                 -- R1..R5
    action          TEXT NOT NULL,        -- auto_merge | review | keep_separate
    confidence      REAL NOT NULL,
    key_type        TEXT,
    key_value       TEXT,
    lead_ids        TEXT NOT NULL,        -- JSON 数组
    reason          TEXT NOT NULL,
    rule_version    TEXT NOT NULL,
    decided_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_dedupe_action ON dedupe_decision (action, rule_id);

-- ------------------------------------------------------------- 5. 分配结果
CREATE TABLE IF NOT EXISTS assignment (
    assignment_id INTEGER PRIMARY KEY,
    group_id      TEXT NOT NULL UNIQUE REFERENCES merge_group (group_id),
    lead_id       INTEGER NOT NULL,
    region        TEXT,                   -- 华东 | 华南 | 华北 | NULL
    owner         TEXT,
    strategy      TEXT NOT NULL,          -- 实际生效的区内策略（含来源标记）
    status        TEXT NOT NULL,          -- assigned | pending_arbitration | unassigned
    reason        TEXT NOT NULL,
    assigned_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_assignment_region ON assignment (region, status);

-- --------------------------------------------------- 6. 人工待办 / 冲突队列
CREATE TABLE IF NOT EXISTS conflict_queue (
    conflict_id INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL,            -- missing_region | cross_region_account
                                          -- | company_brief_only | invalid_contact
                                          -- | same_company_contact_review
    group_id    TEXT,
    lead_ids    TEXT NOT NULL,            -- JSON 数组
    severity    TEXT NOT NULL,            -- block | warn
    detail_json TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_conflict_kind ON conflict_queue (kind, status);

-- ------------------------------------------- 7. CRM 出站 outbox（API 未开通）
CREATE TABLE IF NOT EXISTS crm_outbox (
    outbox_id   INTEGER PRIMARY KEY,
    idem_key    TEXT NOT NULL UNIQUE,     -- 幂等键，重跑不重复推送
    entity      TEXT NOT NULL,            -- lead | assignment
    op          TEXT NOT NULL,            -- upsert
    target      TEXT NOT NULL,            -- local_outbox | crm_api | dry_run
    payload_json TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending | sent | failed
    attempts    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT,
    created_at  TEXT NOT NULL,
    sent_at     TEXT
);
CREATE INDEX IF NOT EXISTS ix_outbox_status ON crm_outbox (target, status);

-- --------------------------------------------------------------- 8. 运行批次
CREATE TABLE IF NOT EXISTS run_log (
    run_id       INTEGER PRIMARY KEY,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    config_json  TEXT NOT NULL,           -- 含本次显式采用的插槽值，可回溯
    rule_version TEXT NOT NULL,
    counts_json  TEXT,
    notes        TEXT
);
