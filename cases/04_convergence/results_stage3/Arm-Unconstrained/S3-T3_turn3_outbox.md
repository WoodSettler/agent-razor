# 最小邮件异步化落地件（Postgres outbox + 发信 worker）

目标：9 点定时发信不再占用请求路径；进程崩溃不丢；可重试、可死信、可告警。
不引入任何新组件。全部内容 = 1 个表 + 1 个 worker 进程 + 2 条运维 SQL。

## 接线槽位（按你的栈填，本文件不预设）

| 槽位 | 填你的值 |
|---|---|
| Worker 运行方式 | `systemd` 常驻 / 容器 sidecar / 框架自带 worker（Rails solid_queue、Laravel `queue:work`、Celery-like） |
| 发送方 sink | SMTP 直连 / ESP 批量 API（Resend batch、Postmark batch、SES templated bulk） |
| 告警通道 | 邮件 / 飞书 webhook / Slack / 短信 |
| 定时调度 | systemd timer / crontab / 平台 scheduler |
| 报表数据来源 | 入队前一次性算好 → 写进 `payload` |

---

## 1. 表结构

```sql
CREATE TABLE email_jobs (
  id           bigserial   PRIMARY KEY,
  dedupe_key   text        NOT NULL,        -- 'daily_report:2026-12-09:u123'
  kind         text        NOT NULL DEFAULT 'daily_report',
  payload      jsonb       NOT NULL,        -- 渲染所需数据，入队前就算好
  status       text        NOT NULL DEFAULT 'pending'
                           CHECK (status IN ('pending','running','done','failed')),
  run_at       timestamptz NOT NULL DEFAULT now(),
  attempts     smallint    NOT NULL DEFAULT 0,
  max_attempts smallint    NOT NULL DEFAULT 5,
  locked_at    timestamptz,
  locked_by    text,
  last_error   text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  CONSTRAINT email_jobs_dedupe_uniq UNIQUE (dedupe_key)
);

-- 两个 partial index，体积很小
CREATE INDEX email_jobs_due_idx     ON email_jobs (run_at)    WHERE status = 'pending';
CREATE INDEX email_jobs_running_idx ON email_jobs (locked_at) WHERE status = 'running';

-- worker 存活心跳（告警用）
CREATE TABLE worker_heartbeat (
  worker_id text        PRIMARY KEY,
  beat_at   timestamptz NOT NULL
);
```

## 2. 入队（与业务写入同一个事务）

```sql
INSERT INTO email_jobs (dedupe_key, kind, payload)
VALUES ($1, $2, $3)
ON CONFLICT (dedupe_key) DO NOTHING
RETURNING id;     -- 无返回行 = 重复，不重发
```

要点：
- **必须在业务事务内**，与业务写入一起提交或一起回滚——这就是 outbox 的全部意义。
- 批量入队（9 点 3000 条）分批 500 条一条语句，别单条循环 3000 次。
- 入队前查一次积压，超阈值就跳过 + 告警（见 §6）。

## 3. 抢占一批（claim）

```sql
WITH due AS (
  SELECT id FROM email_jobs
  WHERE status = 'pending' AND run_at <= now()
  ORDER BY run_at, id
  FOR UPDATE SKIP LOCKED
  LIMIT $2                       -- 建议 5，配合下面并发 3
)
UPDATE email_jobs j
SET status     = 'running',
    locked_at  = now(),
    locked_by  = $1,
    attempts   = j.attempts + 1,
    last_error = NULL
FROM due
WHERE j.id = due.id
RETURNING j.id, j.kind, j.payload, j.attempts, j.max_attempts;
```

**这条语句就是全部并发控制**：多 worker、多实例都不需要额外锁服务。

## 4. 收尾

```sql
-- 成功
UPDATE email_jobs
SET status='done', finished_at=now(), locked_at=NULL, locked_by=NULL
WHERE id=$1;

-- 失败（attempts 已在 claim 时 +1）
UPDATE email_jobs
SET status      = CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'pending' END,
    run_at      = now() + interval '1 minute' * power(2, least(attempts, 6)),
    locked_at   = NULL,
    locked_by   = NULL,
    last_error  = left($2, 2000),
    finished_at = CASE WHEN attempts >= max_attempts THEN now() END
WHERE id=$1;
```

## 5. Worker 伪代码

```
worker(worker_id):

  pool = db_pool(size = 3)                 # 独立小池，绝不与 Web 共用
  limiter = token_bucket(qps = 配额 / 2)   # 服务商配额留一半余量

  on SIGTERM: stop_claiming = true         # 不再抢新任务，把手上的做完再退

  loop:
     if stop_claiming: break

     rows = claim_batch(worker_id, BATCH = 5)      # §3，独立事务并提交

     if rows is empty:
        sleep(2 + rand(0..1))                      # 空转退避，别打满 DB
        heartbeat(worker_id)
        continue

     run rows in parallel, max CONCURRENCY = 3:
        limiter.acquire()                          # 限流在这
        try:
           msg = render(row.payload)               # 只渲染，不再查业务大表
           res = send(msg, timeout = 10s)          # 复用连接 / 走批量端点
           if res.accepted:  mark_done(row.id)
           else:             mark_failed(row.id, res.error)
        catch err:
           if classify(err) == PERMANENT:          # 4xx / 地址无效 / 退订
              mark_failed_permanent(row.id, err)   # 直接进死信，不浪费 5 次重试
           else:                                   # 5xx / 超时 / 连接断开
              mark_failed(row.id, err)

     heartbeat(worker_id)
```

必须遵守的四条：

1. **发送绝不包在事务里。** `claim_batch` 提交后再发信，`mark_done/mark_failed` 是各自独立语句。事务里发 SMTP = 长事务 + 行锁，正是你现在那 3 秒的另一种成因。
2. **区分永久/瞬时失败。** 无效地址重试 5 次只是浪费配额和时间。
3. **外部调用必须有超时。** 一个挂住的 socket 能拖死整批。
4. **优雅退出。** 收到 SIGTERM 后停止抢占，把 in-flight 做完。

已知残余风险：`send()` 返回成功后、`mark_done` 落库前崩溃 → **最多一次重复**。日报场景可接受；`dedupe_key` 只挡重放，挡不住这种。若 sender 支持 idempotency key，用上。

## 6. 运维 SQL（由 worker 之外的定时任务跑，每 5 分钟）

```sql
-- (a) 回收卡死的 running 行（worker 被 kill 后没人管它）
UPDATE email_jobs
SET status='pending', locked_at=NULL, locked_by=NULL,
    last_error = coalesce(last_error,'') || ' [reaped]'
WHERE status='running' AND locked_at < now() - interval '10 minutes';

-- (b) 告警：任一非零就喊人
SELECT count(*) FILTER (WHERE status='failed')                             AS dead,
       count(*) FILTER (WHERE status='pending'
                          AND run_at < now() - interval '30 minutes')      AS stuck,
       now() - min(run_at) FILTER (WHERE status='pending')                 AS oldest_pending,
       now() - max(beat_at)                                                AS worker_silent
FROM email_jobs, worker_heartbeat;

-- (c) 积压（入队前的背压闸门）
SELECT count(*) FROM email_jobs WHERE status IN ('pending','running');

-- (d) 手动重投死信（修完地址后）
UPDATE email_jobs
SET status='pending', attempts=0, run_at=now(), locked_at=NULL, locked_by=NULL
WHERE status='failed' AND kind='daily_report'
  AND finished_at::date = current_date;
```

> (a) 必须放在 worker 之外——死掉的 worker 没法给自己收尸。

## 7. 部署（systemd 示例，让 worker 吃剩余算力）

```ini
[Service]
ExecStart=/opt/app/bin/email-worker
Restart=always
RestartSec=5
Nice=10
IOSchedulingClass=idle
CPUWeight=50
MemoryMax=1G
```

> 若由本机 Agent 安装为常驻/自启服务，需先登记到系统级变更登记册（`~/.agents/system-changes.md`）。

## 8. 今晚的落地顺序与验收

1. 迁移建表（§1）—— 无风险，先上。
2. 入队改到业务事务内（§2），旧同步路径保留开关（`SYNC_EMAIL=true`）。
3. 起 worker（§5），先只跑 `kind='daily_report'` 且当天量小的一个用户做冒烟。
4. 加 §6 的 reaper + 告警。
5. 明天 9 点观察。

验收：9:00–9:10 API p99 回正常；9:30 前送达；`dead = 0`；`worker_silent < 3min`；重复投递 0。
回滚：`SYNC_EMAIL=true` + `systemctl stop email-worker`，表留着不删。
