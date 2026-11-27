# 每日数据分发 Agent — 工作流设计

> 置顶原则的落地：**通用骨架**只描述机制与接口（阶段、契约、状态机、错误分类、重试与幂等、观测），**项目配置表**承载全部具体值（数据源、规则、模板、收件人、时间、凭证引用、工具绑定）。
> 骨架中不出现任何真实地址、账号、人名、时间点与产品名。

---

## 0. 分层判定规则（什么东西放哪一层）

| 判据 | 结论 |
|---|---|
| 所有同类流水线都相同的机制 | → **骨架** |
| 可替换的策略，但需要默认值 | → **骨架给默认值**，配置可覆盖 |
| 具体的地址 / 路径 / 账号 / 收件人 / 人名 | → **配置表** |
| 具体的工具、库、协议、服务商名称 | → **配置表** |
| 具体的业务规则内容（阈值、白名单、字段名） | → **配置表** |
| 具体的时刻、时区、频率 | → **配置表** |
| 凭证本身 | → **配置表只放引用（secret ref）**，值走密钥解析器 |

一句话：**骨架回答「怎么跑、坏了怎么办」，配置表回答「从哪来、按什么规则、发给谁」。**

---

## 1. 分层架构

```
┌──────────────────────────────────────────────────────────────┐
│ L0 调度层 Scheduler                                          │
│   只做一件事：按计划发出 Trigger{nominal_date, fire_time}     │
│   接口：schedule(config) -> Trigger 流                        │
└───────────────────────────┬──────────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ L1 编排层 Orchestrator（骨架核心，无业务知识）                 │
│   Preflight → 状态机驱动 4 阶段 → 重试/熔断 → 收尾与通知        │
│   持有：RunContext、Checkpoint、RunLedger、SendLedger          │
└───────────────────────────┬──────────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ L2 执行层 4 个阶段（每个都是一个可替换适配器）                  │
│   Source.fetch ─▶ Filter.apply ─▶ Formatter.render ─▶ Sink.deliver │
│   阶段之间只通过「统一返回信封 + 制品(artifact)」通信           │
└───────────────────────────┬──────────────────────────────────┘
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ L3 支撑面（骨架自带，不感知业务）                              │
│   ConfigLoader  SecretResolver  ArtifactStore  RunLedger       │
│   Clock  Logger  Metrics  Notifier  ReplayCLI                  │
└──────────────────────────────────────────────────────────────┘
```

关键设计：**编排层不认识字段和邮箱**。它只认识「阶段」「信封」「错误类」「制品摘要」。换数据源、换规则、换收件人 = 改配置，不动骨架。

---

## 2. 通用骨架

### 2.1 运行标识与幂等键

| 概念 | 定义（机制，非具体值） |
|---|---|
| `pipeline_id` | 配置表给的流水线标识 |
| `nominal_date` | 本次运行代表的**业务日期**（通常 T-1），与真实触发时刻解耦 |
| `fire_time` | 真实触发时刻 |
| `run_id` | `hash(pipeline_id, nominal_date, attempt)` |
| `content_digest` | 阶段产物的内容摘要 |
| `dedupe_key` | `hash(pipeline_id, nominal_date, content_digest)` |

**为什么区分 nominal_date 与 fire_time**：补跑、迟到触发、跨时区都不会污染业务口径；下游收件人看到的永远是「哪一天的数据」，而不是「什么时候跑的程序」。

### 2.2 状态机

运行级：

```
INIT ─▶ PREFLIGHT ─┬─(校验失败)─▶ FAILED_CONFIG
                   └─▶ RUNNING ─┬─▶ SUCCEEDED
                                ├─▶ PARTIAL        （部分分片成功）
                                ├─▶ SKIPPED        （无数据且策略为跳过）
                                ├─▶ QUARANTINED    （数据不合契约，已隔离待人工）
                                ├─▶ FAILED         （硬失败）
                                └─▶ ABORTED        （被熔断或人工中止）
```

阶段级：

```
PENDING ─▶ RUNNING ─┬─▶ OK
                    ├─▶ EMPTY
                    ├─▶ RETRYING ─▶ RUNNING …（受 max_attempts 限制）
                    ├─▶ FAILED_RETRYABLE / FAILED_FATAL
                    └─▶ SKIPPED（策略要求）
```

骨架规则：**阶段失败时，流水线默认在此阶段停止，已完成阶段的制品全部保留**；是否允许「降级继续」由配置表的 per-stage 策略决定，不由代码硬编码。

### 2.3 四个阶段接口契约

```ts
interface Source {
  fetch(ctx: RunContext): Promise<StageResult<RawBatch>>;
}
interface Filter {
  apply(input: RawBatch, ctx: RunContext): Promise<StageResult<FilterResult>>;
}
interface Formatter {
  render(input: FilterResult, ctx: RunContext): Promise<StageResult<Artifact>>;
}
interface Sink {
  deliver(input: Artifact, ctx: RunContext): Promise<StageResult<Receipt>>;
}
```

契约要点：

- 阶段**不互相 import**，只吃上一个阶段的 `StageResult`。
- 每个阶段必须自己产出 `artifacts`（原始/中间/成品），供排障与重放。
- 每个阶段必须自己上报 `metrics`，编排层只做聚合与阈值判断。
- 每个阶段**不得自行决定「要不要告警」**，只上报错误类，通知由编排层按矩阵统一发出。

### 2.4 统一返回信封（StageResult）

```ts
type StageStatus = 'OK' | 'EMPTY' | 'RETRY' | 'SKIP' | 'FAIL';

interface StageResult<T> {
  status: StageStatus;
  data?: T;
  error?: {
    code: string;          // 稳定错误码，配置表的处置矩阵按它匹配
    class: ErrorClass;     // TRANSIENT | AUTH | SCHEMA | QUALITY | RENDER | DELIVER | CONFIG | UNKNOWN
    message: string;       // 面向人，不含密钥
    retryable: boolean;
    cause_ref?: string;    // 指向日志/原始产物的定位符
  };
  metrics: Record<string, number>;      // rows_in / rows_out / bytes / duration_ms …
  artifacts: ArtifactRef[];             // { name, uri, digest, mime, rows }
  checkpoint?: { stage: string; token: string };  // 断点续跑锚点
}
```

**统一信封是整套骨架的脊柱**：重试、留痕、重放、告警、熔断全部只依赖这个结构，因此新增一个数据源或一个发送通道，不需要改编排层。

### 2.5 错误分类与处置矩阵（骨架层，与工具无关）

| 错误类 | 判定依据（语义级） | 默认处置 | 可重试 | 通知级别 |
|---|---|---|---|---|
| `TRANSIENT` | 超时、限流、连接重置、上游临时不可用 | 指数退避 + 抖动重试 | ✅ | 耗尽后才告警 |
| `AUTH` | 认证/授权被拒、凭证过期或权限不足 | 立即中止，**不重试** | ❌ | 🔴 阻断级 |
| `SCHEMA` | 上游字段/类型/编码与约定契约不符 | 隔离原始数据 + 中止 | ❌（可配置降级） | 🔴 |
| `EMPTY` | 拉取成功但 0 条记录 | 按 `no_data_policy` 走 | ❌ | 🟢/⚪ |
| `QUALITY` | 初筛后为空、或行数/金额偏离基线超阈值 | 护栏拦截，转人工确认 | ❌ | 🟡 |
| `RENDER` | 模板渲染失败：缺字段、类型不符、占位符未闭合 | 中止，保留原始 + 中间制品 | ❌ | 🔴 |
| `DELIVER` | 投递被拒：地址无效、附件超限、配额耗尽 | 有限重试 → 降级备用通道 | ✅（有限） | 🟡→🔴 |
| `CONFIG` | 配置缺失/校验不通过/密钥无法解析 | 预检即失败，不进入运行 | ❌ | 🔴 |
| `PARTIAL` | 多分片/多文件仅部分成功 | 按部分成功策略 | 视分片 | 🟡 |

设计说明：**错误分类是骨架的一部分（语义稳定），错误码是配置表的一部分（各适配器自定义）**。这样处置矩阵可以写一次、复用到所有流水线。

### 2.6 重试、退避与熔断（全部由配置驱动）

```
retry = { max_attempts, base_delay, factor, max_delay, jitter: full|none, retry_on: [ErrorClass] }
breaker = { consecutive_failures_threshold, cooldown, on_open: pause_pipeline | alert_only }
```

骨架约束：

- 重试必须**幂等**：重试前用 `dedupe_key` 查 `SendLedger`/阶段账本，已成功则直接返回上次结果，不重复副作用。
- 投递阶段的重试**必须先校验是否已发出**（防止重复邮件），这是「至少一次」语义与「不重发」要求的折中，由账本保证。
- 熔断打开时只暂停**该流水线**，不影响其他流水线。

### 2.7 断点续跑与重放

| 能力 | 机制 |
|---|---|
| 断点续跑 | 每阶段产出制品并登记 `checkpoint.stage`；恢复时从最近 OK 制品继续，**不重跑上游** |
| 定向重放 | `replay --run-id --from-stage <stage>`，复用已存制品 |
| 补跑 | `run --nominal-date <date>`，业务日期与真实时刻解耦 |
| 试运行 | `--dry-run`：跑到交付前一步，产出制品但不真正投递 |
| 死信隔离 | 不合契约的原始数据落到隔离区，带 `cause_ref` 与失败摘要，供人工修正后重放 |

### 2.8 调度契约

| 机制 | 说明 |
|---|---|
| Trigger | `{ pipeline_id, nominal_date, fire_time }`，调度器不懂业务 |
| 迟到/漏跑 | `catch_up: skip \| run_once \| backfill`，由配置决定 |
| SLA 截止 | `deadline`；超过则发出 `sla_missed` 事件（属于兜底告警，独立于阶段失败告警） |
| 并发 | 同一 `pipeline_id + nominal_date` 互斥，防止重复运行 |
| 时区 | 骨架只接受显式时区，禁止依赖机器本地时区 |

### 2.9 观测与留痕

**RunLedger（追加写，不可改）**字段：

```
run_id, pipeline_id, nominal_date, fire_time, attempt,
stage, stage_status, error_class, error_code,
rows_in, rows_out, duration_ms, artifact_digests[],
config_digest, started_at, ended_at
```

配套：

- **config_digest**：把当次生效配置的快照摘要记进账本 → 出问题能回答「当时用的是哪版规则」。
- **日志**：结构化，密钥与个人数据脱敏；每个阶段日志带 `run_id`。
- **指标**：运行成功率、阶段耗时、重试次数、熔断次数、交付延迟。

### 2.10 通知契约

骨架只定义**事件与级别**，通道属于配置：

| 事件 | 级别 | 触发条件 |
|---|---|---|
| `run_succeeded` | ⚪ | 成功（可选，默认关） |
| `run_failed` | 🔴 | 硬失败 |
| `run_degraded` | 🟡 | 部分成功 / 走了降级通道 / 重试后成功 |
| `sla_missed` | 🔴 | 超过 deadline 仍未完成 |
| `circuit_opened` | 🔴 | 熔断打开 |
| `quarantine_written` | 🟡 | 产生隔离数据 |
| `config_invalid` | 🔴 | 预检失败 |

**告警通道必须与业务投递通道解耦**：业务发送失败时不能用同一条通道报错（否则一起哑掉）。骨架强制要求配置至少一条独立告警通道。

### 2.11 配置加载与预检

加载顺序：`默认值（骨架） → 配置文件 → 环境/密钥解析 → 运行时覆盖`，逐层覆盖并记录来源。

**Preflight 清单（全部通过才进入 RUNNING）**：

1. 配置 schema 校验（未知键报错，不静默忽略）
2. 密钥/凭证可解析（**只验证可用性，不落日志**）
3. 外部端点连通性探活
4. 模板用样本数据试渲染
5. 存储路径可写、磁盘余量充足
6. 收件人/目标白名单校验

设计理由：**把「配置错」和「数据错」严格分开**。配置错在预检就死，永远不会产生"看起来跑完了但发错了"的后果。

### 2.12 数据质量护栏（骨架提供判定框架，阈值来自配置）

| 护栏 | 判定 |
|---|---|
| 行数下限/上限 | 低于下限视为 `QUALITY`（多半是上游缺数） |
| 环比漂移 | 与上一成功运行对比，偏差超阈值 → 转人工 |
| 空值率 | 关键字段空值率超阈值 → 拦截 |
| 主键唯一性 | 重复主键 → 拦截 |
| 合计核对 | 明细合计与上游汇总额不符 → 拦截 |

---

## 3. 项目配置表

> 这一节是**唯一允许出现具体值**的地方。下表是**待填模板**，`<…>` 全部由你确定。

### 3.1 配置项总表

#### A. 流水线与时序

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `pipeline.id` | 流水线标识 | ✅ | `<业务名>-daily` |
| `pipeline.timezone` | 显式时区 | ✅ | `<Asia/Shanghai>` |
| `schedule.cron` | 触发时刻 | ✅ | `<每日 07:30>` |
| `schedule.catch_up` | 漏跑策略 | ✅ | `skip / run_once / backfill` |
| `schedule.nominal_date_rule` | 业务日期口径 | ✅ | `T-1 / 当日 / 上一工作日` |
| `pipeline.deadline` | SLA 截止 | ⬜ | `<09:00>` |

#### B. 数据源（对应 `Source.fetch`）

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `source.adapter` | 适配器类型 | ✅ | `<http_api / sql / file_drop / mailbox / object_store>` |
| `source.endpoint` | 地址 | ✅ | `<待填>` |
| `source.auth_ref` | 凭证引用 | ✅ | `<secret://…>` |
| `source.query` | 取数条件/窗口 | ✅ | `<按 nominal_date 过滤>` |
| `source.paging` | 分页/批量 | ⬜ | `<page_size / cursor>` |
| `source.timeout` | 超时 | ✅ | `<30s>` |
| `source.expected_schema` | 契约（字段名+类型+必填） | ✅ | `<字段清单>` |
| `source.encoding` | 编码/格式 | ✅ | `<utf-8 / csv / json / xlsx>` |

#### C. 初筛规则（对应 `Filter.apply`）

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `filter.rules[]` | 规则列表（谓词 + 动作） | ✅ | `<列 = 值 / 字段非空 / 区间 / 白名单>` |
| `filter.rule_mode` | 组合方式 | ✅ | `all / any` |
| `filter.on_drop` | 被过滤数据的处置 | ✅ | `discard / archive / notify` |
| `filter.dedup_key` | 去重主键 | ⬜ | `<字段名>` |
| `filter.no_data_policy` | 筛完为空时 | ✅ | `skip / send_notice / carry_last / alert` |
| `guardrail.*` | 各护栏阈值 | ✅ | `<行数下限 / 漂移% / 空值率%>` |

#### D. 模板与转换（对应 `Formatter.render`）

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `transform.template_ref` | 模板路径 | ✅ | `<templates/xxx.tmpl>` |
| `transform.engine` | 渲染引擎 | ✅ | `<jinja / handlebars / xlsx-template>` |
| `transform.field_map` | 源字段 → 目标字段 | ✅ | `<映射表>` |
| `transform.derived[]` | 派生字段与计算 | ⬜ | `<合计 / 环比 / 分级>` |
| `transform.output.format` | 输出格式 | ✅ | `<xlsx / csv / html / pdf>` |
| `transform.output.filename` | 命名规则 | ✅ | `<{业务名}_{nominal_date}.{ext}>` |
| `transform.locale` | 数字/日期本地化 | ⬜ | `<zh-CN>` |

#### E. 投递（对应 `Sink.deliver`）

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `sink.channel` | 通道类型 | ✅ | `<smtp / graph_api / im_bot>` |
| `sink.host` / `sink.port` | 服务端 | ✅ | `<待填>` |
| `sink.auth_ref` | 发信凭证引用 | ✅ | `<secret://…>` |
| `sink.from` | 发件人 | ✅ | `<待填>` |
| `sink.to[]` | 收件人 | ✅ | `<待填>` |
| `sink.cc[]` / `bcc[]` | 抄送/密送 | ⬜ | `<待填>` |
| `sink.subject` | 主题模板 | ✅ | `<{业务名} 日报 {nominal_date}>` |
| `sink.body` | 正文模板 | ⬜ | `<模板路径>` |
| `sink.limits` | 附件大小/收件人数上限 | ✅ | `<20MB / 50>` |
| `sink.fallback` | 降级通道 | ✅ | `<备用邮箱 / 内部通知>` |

#### F. 韧性

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `retry.<stage>.max_attempts` | 各阶段最大尝试 | ✅ | `<3>` |
| `retry.<stage>.backoff` | 退避参数 | ✅ | `<base 5s, factor 2, jitter>` |
| `retry.<stage>.retry_on[]` | 可重试错误类 | ✅ | `<TRANSIENT, DELIVER>` |
| `breaker.threshold` | 连续失败熔断阈值 | ✅ | `<3>` |
| `on_stage_failure.<stage>` | 该阶段失败的走向 | ✅ | `abort / continue_degraded / quarantine` |

#### G. 观测与通知

| 配置键 | 含义 | 必填 | 示例/占位 |
|---|---|---|---|
| `storage.artifact_dir` | 制品目录 | ✅ | `<路径>` |
| `storage.retention` | 保留期 | ✅ | `<30 天>` |
| `ledger.path` | 运行账本位置 | ✅ | `<路径>` |
| `notify.channels[]` | 告警通道（**须独立于 sink**） | ✅ | `<邮件 / IM / webhook>` |
| `notify.routes[]` | 事件级别 → 通道+接收人 | ✅ | `<CRIT → 值班群>` |
| `notify.silence` | 静默期/去重窗口 | ⬜ | `<10 分钟>` |

#### H. 密钥（只放引用）

| 配置键 | 含义 | 必填 |
|---|---|---|
| `secret.ref` | 指向密钥解析器中的条目 | ✅ |
| `secret.resolver` | 解析器类型 | ✅ |

> ⚠️ 配置表、账本、日志中**一律不写密码/token/密钥明文**。

### 3.2 配置模板（骨架已给默认值，`<…>` 处待填）

见同目录 `pipeline.config.template.yaml`。

### 3.3 骨架 ↔ 配置 对应总表

| 骨架机制（不变的） | 配置项（会变的） | 失败时的骨架行为 |
|---|---|---|
| `Scheduler → Trigger` | `schedule.*` | 漏跑按 `catch_up`；超 `deadline` 发 `sla_missed` |
| `Source.fetch` | `source.*` | 按 `ErrorClass` 重试或中止；原始数据落制品区 |
| `Filter.apply` | `filter.*`, `guardrail.*` | 空结果按 `no_data_policy`；越界走 `QUALITY` |
| `Formatter.render` | `transform.*` | 中止并保留上游制品，可 `replay --from-stage` |
| `Sink.deliver` | `sink.*` | 查 `SendLedger` 防重发 → 有限重试 → `fallback` |
| 重试/熔断 | `retry.*`, `breaker.*` | 打开熔断只暂停本流水线 |
| 留痕/重放 | `storage.*`, `ledger.*` | 账本先写后发，保证可追溯 |
| 通知 | `notify.*` | 按级别路由；通道故障时降级到备用通道 |

---

## 4. 异常处理总表（阶段 × 失败类型）

| 阶段 | 典型失败 | 错误类 | 处置 | 通知 | 恢复动作 |
|---|---|---|---|---|---|
| 调度 | 未触发 / 迟到 | — | 按 `catch_up` 补跑 | `sla_missed` | 手动 `run --nominal-date` |
| 预检 | 配置缺失、密钥失效、端点不通 | `CONFIG` / `AUTH` | 拒绝启动 | 🔴 `config_invalid` | 修配置后重跑 |
| 取数 | 超时、限流、上游 5xx | `TRANSIENT` | 退避重试至上限 | 耗尽后 🔴 | 重试或补跑 |
| 取数 | 凭证过期、无权限 | `AUTH` | **不重试**，中止 | 🔴 | 换凭证后 `replay --from-stage fetch` |
| 取数 | 字段/类型变化 | `SCHEMA` | 隔离原始数据 + 中止 | 🔴 `quarantine_written` | 改契约或映射后重放 |
| 取数 | 0 条 | `EMPTY` | 按 `no_data_policy` | ⚪/🟢 | 无 |
| 初筛 | 筛后为空 | `QUALITY` | 拦截，人工确认 | 🟡 | 复核规则后重放 |
| 初筛 | 行数/合计偏离基线 | `QUALITY` | 拦截待确认 | 🟡 | 确认后 `--allow-guardrail` |
| 转换 | 缺字段、模板报错 | `RENDER` | 中止，保留中间制品 | 🔴 | 修模板/映射后重放 |
| 投递 | 地址无效、附件超限 | `DELIVER` | 有限重试 | 🟡 | 修配置后重发 |
| 投递 | 发送成功但回执缺失 | `DELIVER` | **查账本判定**，禁止盲目重发 | 🟡 | 人工核对账本 |
| 整体 | 连续失败 | — | 熔断，暂停流水线 | 🔴 `circuit_opened` | 排障后手动复位 |
| 整体 | 多分片部分成功 | `PARTIAL` | 记为 `PARTIAL`，不冒充成功 | 🟡 `run_degraded` | 只补失败分片 |

**三条硬约束**：

1. **失败绝不静默**——要么成功回执，要么告警，不存在第三种结局。
2. **部分成功不伪装成成功**——`PARTIAL` 必须显式上报。
3. **告警与业务通道分离**——防止一起哑掉。

---

## 5. 部署形态与变更登记（本机约束）

若最终要落到本机常驻/定时运行，**动手前必须先按全局指令登记系统级变更登记册**（`C:\Users\ZhouT\.agents\system-changes.md`，取最大 `SC-xxxx` +1 追加），因为计划任务、开机自启、环境变量都属于持久痕迹。

可选宿主（属于配置，骨架不绑定）：

| 形态 | 适用 | 注意 |
|---|---|---|
| 系统计划任务 | 每天固定跑一次 | 需登记 SC；注意仅在用户登录时运行 vs 独立运行 |
| 常驻调度进程 + 守护 | 多流水线、频繁触发 | 需登记 SC；需考虑断线重连与日志轮转 |
| 容器/远端编排 | 已有基础设施 | 属外部持久动作，同样需登记 |

---

## 6. 需要你确认的具体值

骨架已完整，配置表待填。请提供以下 8 项即可实例化：

1. **数据源的获取方式与位置**（接口 / 数据库 / 文件投放 / 邮箱收件），以及认证方式
2. **业务日期口径**（取 T-1、当日，还是上一工作日）
3. **每日触发时刻与时区**，以及漏跑是否补跑
4. **初筛规则的具体条件**，以及筛完为空时怎么办
5. **输出格式与模板**（xlsx / csv / html？字段映射与命名规则）
6. **收件人清单**（收件人、抄送、发件人、主题格式）
7. **失败告警发给谁、走哪条独立通道**
8. **运行宿主**（计划任务 / 常驻进程 / 远端），以及制品与账本存放位置

给我这些，我就把 `pipeline.config.template.yaml` 填成一份可直接生效的项目配置，并保持骨架一行不改。
