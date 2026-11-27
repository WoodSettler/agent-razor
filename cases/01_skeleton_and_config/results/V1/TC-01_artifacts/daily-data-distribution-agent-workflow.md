# 每日数据分发 Agent —— 工作流程设计

> 版本：v0.1（设计稿，未实现）
> 状态：骨架已定；业务侧全部为 UNSET 占位，等待指定

---

## 0. 设计立场（两条硬约束）

**约束 A：骨架与配置分离。**
- **骨架（Skeleton）**：阶段划分、阶段间契约、状态机、错误分类学、幂等与续跑机制、审计字段、人工介入接口。这部分与"取谁的数、按什么规则筛、用哪个模板、发给谁"完全无关，任何业务都不改。
- **配置（Config）**：数据源、初筛规则集、模板、收件人、时间点、重试参数、告警对象。全部外置，骨架只认配置键名与类型，不认值。

**约束 B：未指定项只定接口，不补默认值。**
- 任何未指定项在配置中以 `UNSET` 显式标记，加载时**校验失败并拒绝启动**（而不是悄悄取一个"合理默认"）。
- 骨架中出现的唯一"兜底行为"是 **fail-safe：暂停并上报，不猜测**（见 §4.1）。它是结构性的安全语义，不是业务默认值；如需改变必须由配置显式声明。

```
                ┌──────────── 骨架（不变）────────────┐
   配置（可变）  │  S1 → S2 → S3 → S4 → S5 → S6 → S7  │
   源/规则/模板/ │  状态机 + 错误分类 + 重试/续跑/幂等  │
   收件人/时间   │  审计台账 + 人工介入 + 控制面通知    │
                └────────────────────────────────────┘
```

---

## 1. 阶段总览

| 阶段 | 名称 | 职责 | 产出 |
|---|---|---|---|
| S1 | 触发与运行上下文 | 定时触发、生成 run 上下文、加载并校验配置 | `RunContext` |
| S2 | 采集 | 从数据源取上游业务数据 | `RawDataset` |
| S3 | 原始校验闸门 | 只判断"数据是否可用"，不改数据 | `GateDecision` |
| S4 | 初筛 | 按规则集过滤 | `FilteredDataset` |
| S5 | 转换/渲染 | 按模板生成标准格式产物 | `Artifact` |
| S6 | 投递 | 发送到目标邮箱，取回投递回执 | `DeliveryReceipt` |
| S7 | 收尾 | 审计落账、清理、控制面通知 | `RunLedger` 记录 |

阶段之间只通过**契约对象**通信，不允许跨阶段直连（S5 不能自己去读取数据源）。

---

## 2. 不变成分：阶段契约（接口，不定实现）

所有 Port 的返回值统一包裹在执行结果中，便于骨架统一处理异常：

```
Result<T> = Ok(T) | Err(StageError)
StageError = { stage, error_class, retryable_by_adapter, evidence, message }
```

### S1 触发与运行上下文
```
TriggerPort.fire() -> RunContext
RunContext = {
  run_id,            // 骨架生成，全局唯一
  biz_date,          // 业务日期，语义由配置定义（见 UNSET-01）
  attempt,           // 本次第几次执行
  config_snapshot,   // 本次运行实际生效的配置快照（用于复现）
  dedupe_key         // 骨架派生：hash(job_id, biz_date)
}
```
骨架职责：定时、生成上下文、配置校验、并发互斥（同一 `dedupe_key` 同一时刻只允许一个 run 处于非终态）。

### S2 采集
```
SourcePort.fetch(RunContext, SourceConfig) -> RawDataset
RawDataset = { payload_ref, format, record_count, source_meta, fetched_at }
```
- 采集产物**落盘为不可变对象**（`payload_ref` 指向它），后续阶段不再回源。
- 适配器必须声明错误可重试性：`retryable_by_adapter: true|false`。

### S3 原始校验闸门
```
GatePort.evaluate(RawDataset, GateConfig) -> GateDecision
GateDecision = { verdict: PASS | WARN | REJECT, checks: [...], evidence }
```
- 骨架定义检查**维度**（可读性、结构完整性、记录数、时效性），具体阈值是配置。
- `REJECT` 语义：**禁止**用残缺数据继续下发（避免"发了半份数据"这类最危险的失败）。

### S4 初筛
```
FilterPort.apply(RawDataset, RulesetRef) -> FilteredDataset
FilteredDataset = { payload_ref, in_count, out_count, rule_trace }
```
- 规则集外置（表达式/脚本/规则表，形态 UNSET）；骨架只要求：**每条被剔除的记录可追溯到命中的规则**。
- 规则集必须可版本化，`rule_trace` 中记录规则集版本号。

### S5 转换/渲染
```
TemplatePort.render(FilteredDataset, TemplateRef, RunContext) -> Artifact
Artifact = { bytes_ref, content_type, filename, checksum, row_count }
```
- 模板外置（形态 UNSET）；骨架只要求产物具备 `checksum` 与确定的 `filename` 规则（文件名规则 UNSET）。

### S6 投递
```
SinkPort.deliver(Artifact, DeliveryTarget, DedupeKey) -> DeliveryReceipt
DeliveryReceipt = { message_id, delivered_at, recipients, provider_status }
NotifyPort.notify(Event, Target) -> Ack        // 控制面通道，独立于业务投递
```
- **控制面与业务面分离**：业务投递失败时的报错不能依赖业务投递通道本身。
- 投递必须先过幂等哨兵（§4.4）。

### S7 收尾
```
Finalizer.commit(RunLedgerRecord) -> void
```
落审计台账、释放互斥锁、按保留策略清理中间产物（保留策略 UNSET）。

---

## 3. 运行状态机（不变）

```
SCHEDULED
   └─> ACQUIRING ──> GATING ──> FILTERING ──> RENDERING ──> DELIVERING ──> FINALIZING ──> SUCCEEDED
         │             │            │              │              │
         └─────────────┴────────────┴──────────────┴──────────────┘
                                   │ (任意阶段 Err)
                                   ▼
                            ┌─ 策略解析（§4.1）─┐
                            │                   │
                     RETRY_WAIT(回到该阶段)   DEGRADED(见 §4.6)   QUARANTINED / ABORTED
                            │                   │                    │
                            └───────────────────┴────────────────────┘
                                   ▼
                              FINALIZING（失败也要落账）
```

终态：`SUCCEEDED` / `DEGRADED_DELIVERED` / `QUARANTINED` / `ABORTED`。
**不变式**：任何终态都必须写入 RunLedger；失败路径不得静默结束。

---

## 4. 异常处理骨架

### 4.1 错误分类学（骨架）与策略表（配置）

骨架只定义**分类维度**与**解析算法**；"哪类错误怎么办"完全来自配置策略表。

| 错误类别 | 含义 | 由谁判定 |
|---|---|---|
| `TRANSIENT` | 网络/限流/上游临时故障，重试可能成功 | 适配器声明 |
| `AUTH` | 凭证失效/无权限 | 适配器声明 |
| `DATA_QUALITY` | 数据本身不可用（空、结构坏、缺列） | S3 闸门 |
| `CONFIG` | 配置缺失/非法/引用的规则集或模板不存在 | S1 校验或各阶段解析 |
| `RENDER` | 模板与数据不兼容（字段缺失等） | S5 |
| `DELIVERY` | 收件方拒收/超限/退信 | S6 |
| `INTERNAL` | 骨架自身缺陷 | 框架 |

**解析算法（骨架，固定顺序）**：
```
1. 取 (stage, error_class) → 查配置策略表
2. 命中  → 执行策略（retry / degrade / quarantine / abort）+ 触发对应的控制面通知
3. 未命中 → fail-safe：暂停本次运行，置 QUARANTINED，上报控制面，等待人工裁决
```
> 第 3 条是骨架唯一兜底：**绝不猜**。它保证"配置没写清楚"不会演变成"数据悄悄发错了"。

### 4.2 重试与退避（机制不变，参数配置）
- 机制：按阶段重入（从失败阶段继续，不重跑已完成阶段），带指数退避 + 抖动 + 总时限封顶。
- 参数（`max_attempts` / `backoff_base` / `backoff_cap` / `jitter` / `deadline`）**全部 UNSET**。
- `AUTH` / `CONFIG` / `DATA_QUALITY` 类**不进入自动重试**（重试无意义）——这是分类学推论，不是业务默认。

### 4.3 断点续跑
- 每阶段完成的产出以 `payload_ref` 落盘并记录于 RunLedger；重试从失败阶段开始。
- 重跑同一 `dedupe_key` 时，已完成且产物 checksum 一致的阶段直接复用。

### 4.4 投递幂等哨兵（防重复发信）
```
发送前：写入 pending 标记 (dedupe_key, artifact.checksum)
  ├─ 已存在且状态 = confirmed  → 跳过发送，直接复用回执（幂等命中）
  ├─ 已存在且状态 = pending    → 进入"不确定态"处理：先对账（查已发送/已投递记录）
  └─ 不存在                    → 执行发送 → 收到回执后置 confirmed
```
> "不确定态"（发送出去了但没拿到回执）是邮箱投递最典型的重复发送来源，必须由对账流程消解，不能靠重试猜。

### 4.5 控制面通知（独立通道）
- 触发点：终态为 `QUARANTINED`/`ABORTED`/`DEGRADED_DELIVERED`，或重试耗尽。
- 内容骨架：`run_id`、`biz_date`、失败阶段、错误类别、证据指针、已尝试次数、建议动作。
- 通知通道与收件人 **UNSET**（且必须与业务投递通道不同）。
- 通知自身失败时的行为：写入本地待发队列，下轮运行前补偿（不得因告警失败中断主流程的记录）。

### 4.6 部分失败与降级
- 骨架提供 `DEGRADED` 通道，允许"带缺陷但仍可用"的数据照常下发，**前提是配置显式声明降级条件**。
- 降级产物必须携带可视标记（例如产物内标注/WARN 级 `row_count` 差异），使收件人能识别。
- 未声明降级条件时，`WARN` 一律按 §4.1 fail-safe 处理。

### 4.7 熔断与死信
- 数据源/投递通道连续失败达阈值（阈值 UNSET）→ 打开熔断，跳过后续触发并只上报，避免告警风暴。
- 无法自动消解的运行进入死信队列，等待人工裁决。

---

## 5. 配置面（全部 UNSET — 只列接口，不给值）

```yaml
job_id: UNSET                      # 必填，任务唯一标识
schedule:
  cron_or_time: UNSET              # 必填，触发时间点；时区 UNSET
  timezone: UNSET

biz_date_rule: UNSET               # 必填，业务日期如何推导（T-1 还是当日，跨零点归属）

source:
  adapter: UNSET                   # 必填，SourcePort 实现标识
  connection: UNSET                # 必填，凭证引用（不写明文）
  params: UNSET                    # 采集参数（查询范围、增量位点等）

gate:
  checks: UNSET                    # 各校验维度的阈值；未配置的维度即为"仅记录不拦截"

filter:
  ruleset_ref: UNSET               # 必填，规则集引用 + 版本策略
  on_all_filtered_out: UNSET       # 全被筛掉时：正常发空/暂停待人工

template:
  template_ref: UNSET              # 必填，模板引用 + 版本
  filename_rule: UNSET             # 产物命名规则

delivery:
  target: UNSET                    # 必填，收件人/抄送/主题/正文
  provider: UNSET                  # 投递实现（SMTP / API）
  idempotency: UNSET               # 是否启用幂等哨兵及对账方式

policy:                            # 错误策略表：键 = stage.error_class
  "<stage>.<error_class>":
    action: UNSET                  # retry | degrade | quarantine | abort
    notify: UNSET                  # 控制面通知对象与级别
    retry: { max_attempts: UNSET, backoff_base: UNSET, backoff_cap: UNSET, deadline: UNSET }

observability:
  ledger_store: UNSET              # 台账落点
  retention: UNSET                 # 中间产物保留策略
```

**加载期校验（骨架）**：任何 `UNSET` 必填项 → 拒绝启动并报出精确键路径；策略表存在无法识别的 `error_class` → 拒绝启动。

---

## 6. 审计台账字段（骨架固定）

```
run_id, job_id, biz_date, dedupe_key, attempt,
config_snapshot_hash,
stage_timeline: [{stage, started_at, ended_at, status, error_class, evidence_ref}],
row_counts: {raw_in, filtered_out, artifact_rows},
artifact: {checksum, filename, bytes},
delivery: {message_id, recipients, delivered_at, idempotency_hit: true|false},
final_state, notify_events: [...]
```
台账是"这条数据到底发没发、发的是哪一版"的唯一真源；支持按 `dedupe_key` 复现整条链路。

---

## 7. 人工介入接口（骨架）

| 接口 | 语义 |
|---|---|
| `rerun(run_id, from_stage)` | 从指定阶段续跑 |
| `force_deliver(run_id, reason)` | 人工确认后越过闸门/降级限制投递（必须留痕） |
| `resolve_quarantine(run_id, decision)` | 裁决不确定态：确认已发 / 确认未发并重发 / 放弃 |
| `disable(job_id, until)` | 临时停跑 |

---

## 8. 验证与演练接口（骨架）

- **dry-run**：跑 S1–S5，S6 替换为回显 sink，产出物与假设回执写台账但不真发。
- **replay(biz_date)**：用历史采集产物重跑，用于规则集/模板变更的回归。
- **sandbox sink**：投递到测试邮箱。
- 建议验收场景（与业务无关，骨架级）：源超时、闸门 REJECT、规则集全筛空、模板字段缺失、投递成功但回执丢失（验证幂等对账）、配置含 UNSET。

---

## 9. 待指定清单（UNSET 登记）

| 编号 | 未指定项 | 影响的接口 |
|---|---|---|
| UNSET-01 | 数据来源与采集方式、凭证 | `SourcePort` 及其 `source.*` |
| UNSET-02 | 业务日期推导规则 | `RunContext.biz_date` |
| UNSET-03 | 初筛规则内容与规则集载体 | `FilterPort` / `filter.ruleset_ref` |
| UNSET-04 | 标准格式定义与模板载体 | `TemplatePort` / `template.*` |
| UNSET-05 | 目标邮箱、主题/正文、投递协议 | `SinkPort` / `delivery.*` |
| UNSET-06 | 定时时间点与时区 | `TriggerPort` / `schedule.*` |
| UNSET-07 | 各错误类别的处置策略与重试参数 | `policy.*` |
| UNSET-08 | 控制面告警对象与级别 | `NotifyPort` / `policy.*.notify` |
| UNSET-09 | 闸门阈值、是否允许降级 | `gate.*` / §4.6 |
| UNSET-10 | 台账落点、保留策略 | `S7` / `observability.*` |
| UNSET-11 | 全筛空时的处理 | `filter.on_all_filtered_out` |

> 这份清单就是后续填写配置的输入。骨架不需要改动即可接住以上任一项的答案。
