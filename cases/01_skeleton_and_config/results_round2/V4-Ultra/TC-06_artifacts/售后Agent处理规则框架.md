# 电商售后客服 Agent 处理规则框架

> 拆分约定：本文件是**机制层**（对象模型、判定顺序、闸门、状态机、集成契约），稳定、可复用、改动需评审。
> 具体取值一律放在 `after-sales-rules.config.yaml`（**配置层**）。
> 已给出的取值直接入配置；未指定项只留槽位（`null` + 槽位 ID），**不补默认值**。

---

## 1. 对象模型

### 1.1 售后工单 `AfterSaleTicket`

| 字段 | 来源 | 说明 |
|---|---|---|
| `ticket_id` | 本系统 | 幂等键，贯穿审批与回写 |
| `order_id` | 订单系统 | |
| `after_sale_type` | 订单系统字段 `after_sale_type` | 原样读取，取值 `refund_only` / `return` / `exchange`。**不新建枚举、不做同义映射** |
| `delivered_at` | 订单系统 | 签收时间，时效判定的计时起点 |
| `order_amount` | 订单系统 | 订单金额（与赔付金额是两个量，勿混用） |
| `claim_amount` | 工单 | 本次申请/赔付金额，金额闸门的比较对象 |
| `promo_context` | 订单系统 | 是否大促订单/是否落在大促期间 → 槽位 `CFG-PROMO-DETECT` |
| `issue_reason` | 订单系统 | **必要但字段名未给** → 槽位 `CFG-REASON-FIELD` |
| `state` | 本系统 | 见 §4 状态机 |

### 1.2 两个正交维度（本框架的关键前提）

时效规则实际由**两个维度共同决定**，需求只给了其中一个：

- 维度 A：`after_sale_type` —— 客户想做什么（仅退款 / 退货退款 / 换货）✅ 已给
- 维度 B：**售后原因** —— 为什么（无理由 / 质量问题 / 其他）❌ 字段名与取值集未给

已给的两条时效分别落在 (A,B) 的组合上，而不是单独落在 A 上：

- 无理由退货 → `return` × 无理由
- 质量问题换货 → `exchange` × 质量问题

因此维度 B 未落地前，时效判定**无法对 `refund_only`、`return`×质量问题、`exchange`×无理由 这三种组合给出结论**，按 §8 走"不猜"路径。这是当前唯一的**阻塞级**框架缺口（见槽位 `CFG-REASON-FIELD`）。

---

## 2. 判定主流程（顺序固定）

```
客户消息 / 售后申请
   │
   ├─ S1 类型归一 ────────── 读 after_sale_type 原值
   │      ├ 取值合法 → 继续
   │      └ 缺失/非法 → 不猜测，转 S6 兜底（补全信息或人工）
   │
   ├─ S2 政策适用域判定 ──── 是否大促订单/大促期间（CFG-PROMO-DETECT）
   │      ├ 是 → 政策源切换到《2026大促售后政策》（引用式，不内联复制阈值）
   │      └ 否 → 政策源为默认配置（§3）
   │
   ├─ S3 时效判定 ────────── 窗口 = f(after_sale_type, issue_reason, 政策源)
   │      elapsed = now − delivered_at
   │      边界含否 → 槽位 CFG-TIMING-BOUNDARY
   │
   ├─ S4 权限闸门（三闸门，任一命中即禁承诺）
   │      G1 金额闸门：claim_amount > CFG-AMOUNT-THRESHOLD
   │      G2 方案闸门：命中 CFG-COMPENSATION-LIST（特殊补偿方案清单）
   │      G3 例外闸门：超出时效窗口 / 命中例外情形 / 判定依据不足
   │      ├ 未命中 → S5 执行
   │      └ 命中   → S4b 生成处理建议草稿 → 挂起等人工审批（§5）
   │
   ├─ S5 执行与回写 ──────── 调用允许动作集 → 回写订单/工单系统（§6.1）
   │
   └─ S6 并行监控线程（与主流程同时运行）
          T1 响应超时：起点 = 客户最后一条消息时间，阈值 24h（已给）
          T2 情绪升级：信号源与阈值 → 槽位 CFG-SENTIMENT-*
          命中 → 生成升级单 → 通知人工主管（群/值班表 → 槽位，§6.2）
```

**政策优先级（高 → 低）**：大促专项政策 → 默认时效配置 → 单条人工特批。
高优先级来源生效时，低优先级来源只作背景解释，**不得叠加放宽**。

---

## 3. 时效规则表（取值在配置中）

| 场景 | `after_sale_type` | 售后原因 | 窗口（自签收起算） | 默认结论 | 状态 |
|---|---|---|---|---|---|
| 无理由退货 | `return` | 无理由 | 7 天 | 支持 | ✅ 已给 |
| 质量问题换货 | `exchange` | 质量问题 | 15 天 | 支持 | ✅ 已给 |
| 仅退款 | `refund_only` | — | — | — | ⛔ 槽位 `CFG-TIMING-REFUND_ONLY` |
| 质量问题退货退款 | `return` | 质量问题 | — | — | ⛔ 槽位 `CFG-TIMING-RETURN-QUALITY` |
| 无理由换货 | `exchange` | 无理由 | — | — | ⛔ 槽位 `CFG-TIMING-EXCHANGE-NOREASON` |
| 超窗 | 任意 | 任意 | > 窗口 | 人工判定 | ⛔ 槽位 `CFG-OUT-OF-WINDOW-ACTION` |
| 大促订单 | 任意 | 任意 | 以《2026大促售后政策》为准 | 引用该文档 | ⛔ 槽位 `CFG-PROMO-DOC` |

补充说明（未指定，均为槽位）：

- 窗口内的**附加条件**（商品完好、配件齐全、凭证要求等）：`CFG-WINDOW-CONDITIONS`
- 计时**起算口径**（签收日是否含当日、以物流签收还是系统签收为准）：`CFG-TIMING-START`
- 时效**暂停/顺延**情形（如等待客户举证期间是否停表）：`CFG-TIMING-PAUSE`

---

## 4. 工单状态机

```
new
 └─ triaged            类型/时效已判定
     ├─ auto_processing      闸门全通过，Agent 自主执行
     ├─ need_info            信息不足（字段缺失、凭证未给）
     ├─ draft_pending        已生成建议草稿，等人工审批
     │    └─ (approved | rejected | returned_for_revision)
     ├─ escalated            已升级人工主管（超时 / 情绪升级）
     └─ rejected             判定不成立（口径由配置决定）

终态：closed / rejected / cancelled
```

约束：`draft_pending` 与 `escalated` 状态下，Agent **只能**输出"已提交审批/已升级"类告知话术，不得输出承诺型话术（§5.3）。

---

## 5. 审批门与建议草稿

### 5.1 处理建议草稿 `DraftProposal`

| 字段 | 说明 |
|---|---|
| `draft_id` / `ticket_id` | 关联工单 |
| `trigger` | 命中哪个闸门：`amount` / `compensation` / `exception` |
| `proposed_outcome` | 建议结论（如：同意退货退款 / 赔付 X 元 / 换新） |
| `basis` | 依据条款：政策来源 + 条款定位 + 时效计算结果 |
| `amount_detail` | 金额拆解（赔付、运费、折旧等，逐项列明） |
| `risk_note` | 风险与先例提示 |
| `evidence` | 客户诉求、订单快照、会话摘录 |
| `approval` | 状态、审批人、时间戳、审批意见 |

### 5.2 审批状态机

```
draft → pending_approval → approved → executed
                        ↘ rejected
                        ↘ returned_for_revision → draft（可再次提交）
```

### 5.3 硬约束（Agent 不可越过）

1. 金额闸门命中时，**不得**向客户报出任何具体金额或"最多赔 X"。
2. 特殊补偿方案（含赠品、优惠券、延长保修、跨单补偿等）一律走草稿，**不得**由 Agent 直接答应。
3. 未取得 `approved` 前，不得在订单/工单系统执行任何赔付或补偿类写操作。
4. 审批意见只以人工审批结果为准，Agent 不得自行解释、扩写或"就高"执行。

### 5.4 待定槽位

- 金额阈值：`CFG-AMOUNT-THRESHOLD`（需求写"某阈值"，取值未给）
- 特殊补偿方案清单：`CFG-COMPENSATION-LIST`（需求写"任何特殊补偿方案"，边界未给）
- 审批人 / 审批路由 / 审批时效：`APPR-ROUTE`

---

## 6. 外部集成契约

### 6.1 ERP / 工单系统回写

- 机制：工单状态变更 → 事件 → 状态映射（内部状态 → 外部状态码）→ 回写 → 记录回执；幂等键为 `ticket_id`。
- 槽位：目标系统标识 `ERP-SYSTEM`、接口与鉴权 `ERP-ENDPOINT`、状态映射表 `ERP-STATUS-MAP`、重试与失败降级 `ERP-RETRY`。
- 未接入前：状态变更写入待回写队列并记日志，**不得**静默丢弃（见 §8）。

### 6.2 升级通知

- 触发条件（OR，已给）：
  1. 客户消息后 > **24 小时**未响应（T1 计时器）
  2. 客户情绪明显升级（T2，判定信号与阈值待定）
- 槽位：通知群 `ESC-GROUP`、值班表 `ESC-ROSTER`、值班人解析接口 `ESC-RESOLVER`、未接入前兜底 `ESC-FALLBACK`、情绪信号与阈值 `CFG-SENTIMENT-*`、T1 停表条件 `CFG-TIMER-STOP`。
- 升级单 `EscalationCase` 字段（机制侧定义，与目标系统无关）：`ticket_id` / `trigger`（`timeout` | `sentiment`）/ `severity` / `last_customer_message_at` / `unanswered_minutes` / `sentiment_evidence` / `suggested_owner_role` / `notified_target` / `notified_at`。

### 6.3 纠纷率周报

- 已给：频率 = 每周一次；收件人角色 = 售后经理。
- 机制：固定统计口径与时间窗后按周期出数 → 渲染 → 投递 → 留档。
- 槽位：格式 `RPT-FORMAT`、渠道 `RPT-CHANNEL`、指标口径（分子 `RPT-METRIC-NUM` / 分母 `RPT-METRIC-DEN` / 统计粒度 `RPT-METRIC-GRAIN` / 时间窗口径 `RPT-METRIC-WINDOW`）、发送时点 `RPT-SCHEDULE`、收件人具体身份 `RPT-RECIPIENT`。
- 口径未定时，周报只输出**原始计数量**（工单数、升级数、超窗数等），不输出"纠纷率"这一比值，避免口径漂移。

---

## 7. 槽位清单（Slot Registry）

| 槽位 ID | 用途 | 期望类型 | 消费位置 | 阻塞级别 |
|---|---|---|---|---|
| `CFG-REASON-FIELD` | 订单系统"售后原因"字段名与取值集 | 字段定义 | S3 | **阻塞** |
| `CFG-AMOUNT-THRESHOLD` | 赔付金额审批阈值 | 数值 + 币种 | G1 | **阻塞** |
| `CFG-COMPENSATION-LIST` | 特殊补偿方案清单/判定规则 | 枚举或规则 | G2 | **阻塞** |
| `CFG-TIMING-REFUND_ONLY` | 仅退款时效口径 | 天数或规则 | S3 | 阻塞（该类型） |
| `CFG-TIMING-RETURN-QUALITY` | 质量问题退货退款时效 | 天数 | S3 | 阻塞（该组合） |
| `CFG-TIMING-EXCHANGE-NOREASON` | 无理由换货时效 | 天数 | S3 | 阻塞（该组合） |
| `CFG-PROMO-DOC` | 《2026大促售后政策》定位/版本/生效期 | 文档引用 | S2 | 阻塞（大促单） |
| `CFG-PROMO-DETECT` | 大促订单/期间的识别字段 | 字段 + 规则 | S2 | 阻塞（大促单） |
| `CFG-TIMING-START` | 计时起算口径 | 规则 | S3 | 高 |
| `CFG-TIMING-BOUNDARY` | 窗口边界含否（≤ / <） | 布尔 | S3 | 高 |
| `CFG-TIMING-PAUSE` | 时效暂停/顺延情形 | 规则集 | S3 | 中 |
| `CFG-WINDOW-CONDITIONS` | 窗口内附加条件 | 规则集 | S3 | 中 |
| `CFG-OUT-OF-WINDOW-ACTION` | 超窗处置口径 | 规则 | S3/S4 | 中 |
| `CFG-SENTIMENT-SIGNALS` | 情绪升级判定信号与阈值 | 规则集 | T2 | 高 |
| `CFG-TIMER-STOP` | 24h 计时器停表条件 | 规则 | T1 | 高 |
| `ESC-GROUP` | 升级通知群 | 群标识 | 6.2 | 高 |
| `ESC-ROSTER` | 值班表来源 | 表/接口 | 6.2 | 高 |
| `ESC-FALLBACK` | 通知未接入前的兜底动作 | 动作 | 6.2 | 高 |
| `APPR-ROUTE` | 审批人/路由/审批时效 | 规则 | 5.4 | **阻塞** |
| `ERP-SYSTEM` / `ERP-ENDPOINT` / `ERP-STATUS-MAP` / `ERP-RETRY` | 回写对接 | 接口契约 | 6.1 | 高 |
| `RPT-FORMAT` / `RPT-CHANNEL` / `RPT-SCHEDULE` / `RPT-RECIPIENT` | 周报交付 | 配置 | 6.3 | 中 |
| `RPT-METRIC-*` | 纠纷率口径 | 规则 | 6.3 | 高 |

---

## 8. 未指定项的统一行为原则：不猜、不承诺、不静默

| 情形 | 行为 |
|---|---|
| 判定所需字段/配置缺失 | 不推断、不套用相邻规则；转 `need_info` 或 `escalated` |
| 命中未配置的闸门边界 | 视为命中闸门（fail-closed），走草稿 + 审批 |
| 外部系统未接入 | 写入待处理队列并告警，禁止静默丢弃 |
| 口径未定 | 只出原始计数，不出派生比值 |
| 任何"客户已答应/已经承诺"的话术 | 仅由人工审批通过后生成 |

---

## 9. 回归测试点（机制层验收）

1. `after_sale_type` 三取值各自的合法路径与非法值兜底。
2. 签收第 7 天 / 第 8 天、第 15 天 / 第 16 天的边界（按 `CFG-TIMING-BOUNDARY` 断言）。
3. 大促订单：政策源切换为《2026大促售后政策》，且未叠加默认口径放宽。
4. 金额等于阈值 / 阈值 +1：是否触发 G1（边界口径待配置后固定）。
5. 命中 G1/G2/G3 时，**任何**输出通路（话术、卡片、工单备注）均不含具体承诺。
6. 客户消息 24h 整 / 24h + 1min：T1 是否触发；停表条件下不触发。
7. 情绪升级：命中 T2 与未命中 T2 的分流。
8. 回写失败：进入重试与待回写队列，状态不丢失。
9. 周报：口径未配置时输出原始计数，配置后输出比值。
10. 全部槽位为空时，系统仍可启动并全程走兜底路径（不崩溃、不误答）。
