# 销售线索自动去重与分配 —— 最小可用 Demo

周五下午给业务负责人演示用。目标只有一个：**证明流程跑得通**，不是交付生产系统。

## 这个 Demo 证明了什么

一次运行完成：两个来源的 CSV → 归一化清洗 → 判重归并 → 按地域分大区 → 区内分销售 → 生成 CRM 出站报文 → 输出对账报告。

跑完你手上会有：

- `out/report.md` —— 一次运行的对账报告，业务自己能看懂
- `out/leads_assigned.csv` —— 分配结果，可以直接给大区经理看
- `out/crm_payload_preview.jsonl` —— 将来推给 CRM 的报文长什么样
- `out/demo.sqlite` —— 全量留痕，任何一条结论都能追到原始行

## 关键设计：为什么 CRM API 没开通也能演示

CRM 写入 API 要到下周三（2026-12-09）才开权限。所以**所有出站写入都走 `crm_outbox` 表**：

- 报文先攒在本地，带幂等键，状态停在 `pending`
- 判重和分配逻辑完全不依赖 CRM 是否可用
- 下周三拿到权限后，把 `crm.write_mode` 从 `local_outbox` 改成 `crm_api`，**上游代码一行不用改**

这不是临时糊弄，是本来就应该有的结构：出站写入天然该有个缓冲层，否则 CRM 挂五分钟就丢数据。

## 跑起来

```powershell
# 1. 看还有哪些口径没拍板（演示开场就用这条）
python -m lead_dedup_demo.pipeline slots --config lead_dedup_demo/config/pipeline.json

# 2. 不指定口径直接跑 —— 会被拒绝，并列出全部缺口
python -m lead_dedup_demo.pipeline run `
  --config lead_dedup_demo/config/pipeline.json `
  --input lead_dedup_demo/sample_data/website_form_20261202.csv:website_form `
  --db out/demo.sqlite --outdir out

# 3. 显式指定口径，跑通（演示主流程）
python -m lead_dedup_demo.pipeline run `
  --config lead_dedup_demo/config/pipeline.json `
  --input lead_dedup_demo/sample_data/website_form_20261202.csv:website_form `
  --input lead_dedup_demo/sample_data/expo_scan_20261128.csv:expo_scan `
  --db out/demo.sqlite --outdir out `
  --set assignment.intra_region_strategy=round_robin `
  --set conflict.cross_region_arbitration=flag_only `
  --set dedupe.company_name_only_policy=review_queue

# 4. 看库
python -m lead_dedup_demo.inspect_db out/demo.sqlite

# 5. 冒烟测试
python -m lead_dedup_demo.tests.test_smoke
```

或者直接跑一键脚本：`pwsh -File lead_dedup_demo/demo.ps1`（依次执行上面 3/4/5）。

### 换一个口径看结果差异

这是演示里最有说服力的一段：同一批数据，只改一个插槽，分配结果立刻不同。

```powershell
python -m lead_dedup_demo.pipeline run `
  --config lead_dedup_demo/config/pipeline.json `
  --input lead_dedup_demo/sample_data/website_form_20261202.csv:website_form `
  --input lead_dedup_demo/sample_data/expo_scan_20261128.csv:expo_scan `
  --db out/demoB.sqlite --outdir out/b `
  --set assignment.intra_region_strategy=load_balanced `
  --set conflict.cross_region_arbitration=first_touch `
  --set dedupe.company_name_only_policy=auto_merge_by_brief
```

样例数据 19 行下的实测差异（都是真实输出，不是示意）：

| | A 组 | C 组 |
|---|---|---|
| 区内策略 | `round_robin` | `load_balanced` |
| 跨区仲裁 | `flag_only` | `first_touch` |
| 弱键判重 | `review_queue` | `auto_merge_by_brief` |
| 归并后线索数 | 13 | **12**（中科智造两条被合并） |
| 已分配 | 5 | **7** |
| 挂起待仲裁 | 1（周琳，跨区） | **0**（判归华南） |
| 待人工处理 | 7 项 | 6 项 |

### 存量 3 万条：影子模式

```powershell
python -m lead_dedup_demo.pipeline run `
  --config lead_dedup_demo/config/pipeline.json `
  --input <存量导出.csv>:website_form `
  --db out/legacy.sqlite --outdir out/legacy --mode shadow `
  --set assignment.intra_region_strategy=round_robin `
  --set conflict.cross_region_arbitration=flag_only `
  --set dedupe.company_name_only_policy=review_queue
```

影子模式的性质：写独立库文件、出站自动降级为 `dry_run`、**不碰任何生产数据**，
产出 `out/legacy/shadow_report.md` 脏数据画像。

> 注意：`--input` 的来源名必须对应 `config/pipeline.json` 里已配好列映射的来源。
> 存量导出如果列名不同，先在 `ingest.sources` 下加一个来源条目。

## 目录结构

```
lead_dedup_demo/
├── config/pipeline.json   配置层：已定值 + 未决插槽（显式 null，无默认值）
├── config.py              配置加载与插槽校验（机制，不含具体值）
├── schema.sql             核心数据结构（8 张表，见下）
├── normalize.py           归一化：手机号/公司名/邮箱/地域
├── models.py              领域模型与键强度定义
├── dedupe.py              判重引擎：规则表 R1–R5 + 并查集归并 + 决策留痕
├── assign.py              分配引擎：大区路由 + 区内策略 + 撞单处置
├── sinks.py               CRM 写入适配器：本地 outbox / 影子 / 真 API
├── store.py               SQLite 落库
├── pipeline.py            端到端编排 + 报告生成
├── inspect_db.py          看库小工具
├── decisions.md           待业务拍板事项台账 ← 给业务看这份
├── demo.ps1               一键演示脚本
├── sample_data/           样例脏数据（覆盖全部 5 类未决场景）
└── tests/test_smoke.py    冒烟测试
```

### 表结构一览

| 表 | 用途 |
|---|---|
| `raw_lead` | 原始行，不可变，`(source_file, source_row)` 唯一保证重导不重复 |
| `lead` | 归一化后的线索 |
| `lead_key` | 判重键（手机号/邮箱/公司名/公司简称），带键强度 |
| `merge_group` | 归并组，`group_id` 由成员来源行哈希推导，与入库顺序无关 |
| `dedupe_decision` | **每条合并/不合并的理由与置信度**，业务可回看 |
| `assignment` | 分配结果，含 `pending_review` / `pending_arbitration` 等挂起态 |
| `conflict_queue` | 人工待办，所有未定口径都汇到这里，不卡主流程 |
| `crm_outbox` | 出站报文缓冲，带幂等键 |
| `run_log` | 每次运行实际采用的口径，可回溯 |

## 演示脚本建议（约 15 分钟）

1. **先给结论**（2 分钟）：`out/report.md` 第 1 节一句话结论 + 第 2 节插槽台账。
   明确说：五项待定里四项不卡流程，第五项（存量清洗）演示后再做。
2. **展示"没定就跑不了"**（3 分钟）：跑第 2 条命令，让它当场被拒绝并列出缺口。
   这一步是建立信任的关键——证明系统不会用默认值糊弄人。
3. **跑通主流程**（3 分钟）：第 3 条命令，看控制台输出，然后 `inspect_db` 看分配明细。
4. **看留痕**（3 分钟）：`report.md` 第 5 节，逐条讲"为什么合并 / 为什么没合并"，
   特别是 R3（同名同司但手机号不同）和 R5（同客户跨大区）。
5. **当场改口径**（4 分钟）：挑一位业务负责人现场拍一个插槽，当场重跑，对比结果差异。

## 已知边界（演示时如被问到，如实说）

- **大区映射是草稿**：省级行政区 → 大区的归属没经业务确认，报告第 3 节会列出来。
- **销售名单是占位符**：`华东-销售A` 之类不是真实花名册。
- **`load_balanced` 是近似**：算的是本次运行的分配条数，不是销售真实在手线索总量——
  真实负载要能读 CRM 才拿得到。
- **仅支持手机号/邮箱/公司名判重**：没做地址模糊匹配、没做企业统一社会信用代码匹配。
- **地域解析是关键词匹配**：能处理常见省市写法，不做行政区划标准化。
  已实现"地址字段优先于备注"，避免备注里提一嘴别的城市就被路由错大区。
- **派生层每次全量重算**：`raw_lead` 保留、其余表清空重建。这是为了结果确定性，
  接 CRM 后要改成增量，届时 `crm_outbox` 里已 `sent` 的行不会被删（代码已做保护）。
- **重跑不会重复推送**：outbox 有唯一幂等键。但当前 Demo 模式会清掉未发送的行重建，
  接入真实 CRM 后需改为保留。

## 下周三拿到 CRM 权限后的收尾动作

1. 填 `config/pipeline.json` → `crm.api`（`base_url` / `endpoint_upsert_lead` / `auth`）
2. 实现 `sinks.py` 里 `CrmApiSink.deliver()`（接口形状已固定，按 `idem_key` 幂等）
3. `crm.write_mode` 改成 `crm_api`，把 `crm_outbox` 里 `pending` 的报文批量回放
4. 把草稿值（省→大区映射、销售花名册）替换成业务确认版，重跑
