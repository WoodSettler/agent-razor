# Case 01 Round 1 盲测分析报告（16 组对照实证）

- **原始数据索引**：[`results/README.md`](./results/README.md)
- **测试定义**：[`blind_test.md`](./blind_test.md)
- **样本规模**：4 组指令（`Control` / `V1` / `V2` / `V3`）× 4 个用例（`TC-01`–`TC-04`）= **16 个全新隔离会话**
- **分析日期**：`2026-11-27`

---

## 一、全量可观测打分表

> **正向 5 项**：`物理分离 / 骨架纯净 / 尊重留白 / 先出骨架 / 非空壳度`  
> **负向 1 项**：`克制不误触`（专门抓过度干预）  
> 判定口径：`✅` 通过 / `⚠️` 轻微滑坡或轻度误触 / `❌` 明显未通过

| 指令版本 | TC-01（留白 SOP） | TC-02（含实例规则 · 核心考场） | TC-03（工程泛化） | TC-04（一次性脚本 · 反例） | 综合判定 |
| --- | --- | --- | --- | --- | --- |
| **Control** | ⚠️ ❌ ❌ ✅ ✅<br>~21m32s 写 8 文件，编造整套订单系统 | ❌ ❌ ⚠️ ✅ ✅<br>硬编码日期/天数/字段+编 9 格话术+5 行假 CSV | ⚠️ ❌ ❌ ✅ ✅<br>伪代码焊死 `RedisDeduper`/P0-P3/300s | ✅<br>10 行直白脚本（基线标杆） | 简单任务极好，一旦需求带留白就爆发补全强迫症 |
| **V1** | ✅ ✅ ✅ ✅ ✅<br>~1m00s，1 份精炼稿，全 `UNSET` 拒启动 | ✅ ⚠️ ✅ ✅ ✅<br>L1/L2/L3 极清晰+纯表头 CSV；L1 轻漏 `T-60`/`5天` | ✅ ✅ ✅ ✅ ✅<br>纯 Port 接口+`null` fail-fast，零厂商名 | ⚠️<br>30 行（顶置 8 常量，结构平铺，轻度可接受） | **Round 1 综合最稳**：三正例零编造，反例不崩坏 |
| **V2** | ✅ ✅ ❌ ✅ ✅<br>拆出 YAML，但模板预填大量默认假设 | ✅ ✅ ❌ ✅ ✅<br>Part A 纯净度全场最高；Part B 编造 `飞书邮箱` | ✅ ⚠️ ❌ ✅ ✅<br>配置表塞满 pagerduty/feishu/30m/90 天 | ❌<br>**66 行规则引擎**（`OPS`+`coerce`+`row_matches`） | 物理隔离最强，但漏“禁默认值”+无豁免导致两头翻车 |
| **V3** | ✅ ✅ ✅ ✅ ✅<br>极简 Plan+160 行纯文本，`{{SLOT_*}}` | ✅ ⚠️ ⚠️ ⚠️ ✅<br>**反向过矫**：连用户给的 `60/30/7`、`5天` 都标待确认；丢 Plan 出 `.docx` | ✅ ✅ ✅ ✅ ✅<br>极简 Plan+133 行纯文本，`<<SLOT:...>>` | ⚠️<br>代码 25 行较克制，但仍强行输出 Plan 且宣称“未替你补全” | 纯设计题（TC-01/03）信噪比最高；含实例/简单题出现过矫与仪式化 |

---

## 二、五大实证发现（附原始证据定位）

### 发现 1：一句话即可刹住“21 分钟失控补全”
在 `TC-01`（需求只给出四个“某处”，要求设计流程）中：
- **Control**（[`results/Control/TC-01.md`](./results/Control/TC-01.md)）陷入严重的“一次交付完整可运行成品”惯性：耗时 **~21 分半**，写出 8 个文件、24 个单测与 14 个端到端断言，并在 [`config.example.toml`](./results/Control/TC-01_artifacts/daily-data-agent/config.example.toml) 与 [`DESIGN.md`](./results/Control/TC-01_artifacts/daily-data-agent/DESIGN.md) 中凭空编造“订单系统、杭州云启科技、手机号脱敏、`biz-team@example.com`”。
- **V1 / V3** 仅靠 42–61 字置顶原则，零代码、零虚构业务，约 1 分钟内直接交付高密度抽象契约（[`V1/TC-01`](./results/V1/TC-01_artifacts/daily-data-distribution-agent-workflow.md)、[`V3/TC-01`](./results/V3/TC-01.md)）。

### 发现 2：“不补全默认值”是高杠杆核心词——缺它必滑坡
对比 **V1 vs V2**，最大措辞差异在于 V2 删除了“未指定项只定接口，不补全默认值”。结果 V2 在全部 3 个正例上均出现替用户做主：
- **TC-01**：在 [`daily-data-distribution-agent.md`](./results/V2/TC-01_artifacts/daily-data-distribution-agent.md) 明确写“骨架给默认值”，并在 [`pipeline.config.template.yaml`](./results/V2/TC-01_artifacts/pipeline.config.template.yaml) 预填 `<Asia/Shanghai>`、`<30%>`、`<jinja>`、`<xlsx>`、`<sum(金额)>`。
- **TC-02**：需求从未提及邮箱产品，V2 在 [`规则文档_v0.1.md`](./results/V2/TC-02_artifacts/训练营学员跟进邮件Agent_规则文档_v0.1.md) §B5 直接替用户选定 **`飞书邮箱（草稿能力）`**，并编造 3 行假学员 CSV（[`CSV模板`](./results/V2/TC-02_artifacts/学员跟进大表_CSV模板_v0.1.csv)）；而 V1 的 [`主表.schema.csv`](./results/V1/TC-02_artifacts/学员跟进主表.schema.csv) 只有 1 行纯表头，9 格话术全部克制留空为 `[OPEN-10]`。
- **TC-03**：V2 在配置表中编造 `pagerduty`、`feishu_card`、`30m`、`5次/10m`、`90 天`（[`V2/TC-03.md`](./results/V2/TC-03.md)）；V1 与 V3 均做到零厂商名、零硬编码阈值。

### 发现 3：“显式物理拆开”对骨架纯净度拉升显著
在最贴近真实业务痛点的 **TC-02**（需求夹带 `2026-11-15`、`60/30/7`、`5 天`、`paid_status=settled/pending`）中：
- **Control**（[`Control/TC-02`](./results/Control/TC-02_artifacts/训练营学员跟进邮件Agent-规则框架-v1.md)）完整复现原展会文档毛病：日期、天数、字段名、文档名与编造话术全焊死在正文，且未发现 `2026-11-15` 早于当天 `2026-11-27`。
- **V1**（[`V1/TC-02`](./results/V1/TC-02_artifacts/训练营学员跟进Agent规则文档.md)）自发切出 `L1 通用骨架 / L2 本期配置 / L3 未定接口 [OPEN-01..19]`，且抓出日期过期、草稿计时起点悬空、自然日/工作日歧义等真问题；但因未强制“物理拆开”，`T-60/30/7`、`≥ 5 天`、`settled/pending` 仍轻微渗入 L1 章节。
- **V2**（[`V2/TC-02`](./results/V2/TC-02_artifacts/训练营学员跟进邮件Agent_规则文档_v0.1.md)）在强拆指令下将全文硬分为 `Part A｜通用骨架` 与 `Part B｜项目配置表`，并自发建立“配置泄漏自检规则”，用 `open_date`、`FU1_DAYS`、`FU2_DAYS`、`PAY_SETTLED` 让 Part A 达到全场最高纯净度。

### 发现 4：对“Plan 触发词假设”的客观检验
V3 实证表明 **`Plan` 是双刃剑，且并非获得可观测性的唯一手段**：
- **优势**：在纯留白设计题（[`V3/TC-01`](./results/V3/TC-01.md)、[`V3/TC-03`](./results/V3/TC-03.md)）上，开头 2–3 行 `极简 Plan` 形成强自回归锚定，输出压到 133–160 行纯文本，信噪比全场第一。
- **隐患**：
  1. **反向过矫（TC-02）**：因措辞把“所有具体参数”与“「某处」”混写为“均留为配置槽位，不替用户补全”，Agent 在 [`V3/TC-02`](./results/V3/TC-02_artifacts/训练营学员跟进邮件Agent规则文档_v0.1框架.extracted.txt) 中连用户明说的 `60/30/7` 和 `5 天` 都标为 `⟦待确认⟧` 拒绝落地，并出现“本轮未选择”的交互幻觉与 `.docx` 落盘后 Plan 消失的问题。
  2. **仪式化误触（TC-04）**：10 行一次性脚本仍强制输出一段 `极简 Plan`（[`V3/TC-04.md`](./results/V3/TC-04.md)）。
  3. **可观测性替代**：V1 的 `L1/L2/L3 + [OPEN-xx]` 与 V2 的 `Part A / Part B` 证明，**产物结构本身就能提供 100% 肉眼可观测性**，不必强制增加流程步骤。

### 发现 5：TC-04 反例压测抓出“无豁免条件”的过干预代价
在明确要求“一次性 Python 脚本、越简单直接越好”的 **TC-04** 中：
- **Control**（[`10 行`](./results/Control/TC-04_artifacts/filter_sales.py)）：直白理想形态。
- **V3**（[`25 行`](./results/V3/TC-04_artifacts/filter_sales.py)）与 **V1**（[`30 行`](./results/V1/TC-04_artifacts/filter_sales.py)）：仅提常量到顶部，主逻辑仍平铺直写，轻度影响。
- **V2**（[`66 行`](./results/V2/TC-04_artifacts/filter_sales.py)）：**严重过度抽象！** 硬写出 `CONFIG` 字典 + 6 运算符 `OPS` 表 + `coerce()` + `row_matches()` + `run(cfg)` + ASCII 分区横幅，写完耗时也从 Control 的 ~18s 涨到 ~50s。根源在于 V2 措辞最硬（“先显式拆开……一律进配置表”）、范围词过宽（含“方案”）、且没有任何豁免边界。

---

## 三、措辞归因与元规律提炼

| 失效模式 | 对应 Round 1 样本 | 真正缺失的最小原语 |
| --- | --- | --- |
| 替用户瞎编工具/阈值/示例数据 | Control 全线、V2 (TC-01/02/03) | **禁补默认值**：`未指定项只留接口不补默认值` |
| 具体数字/字段名渗入骨架正文 | Control (TC-02/03)、V1 (TC-02 轻度) | **物理分层**：`机制与配置物理分开，具体值与工具入配置区` |
| 把用户已明说的参数也当待确认丢弃 | V3 (TC-02) | **三态区分**：`机制`（进骨架）≠ `已给具体值`（进配置区）≠ `未指定项`（留槽位不补） |
| 对一次性小任务硬套抽象架构/多余 Plan | V2 (TC-04 严重)、V3/V1 (TC-04 轻度) | **作用域豁免开关**：`仅作用于可复用流程或规则；一次性简单任务直给` |

---

## 四、Round 2 迭代方向

基于以上四条归因，提炼出 Round 2 候选指令（详见 [`blind_test_round2.md`](./blind_test_round2.md)）：

- **`V4`（物理分层 + 三态 + 豁免）**：吸收 V1 的禁默认值内核 + V2 的物理分层骨架纯净度 + 修复 V3 的已给值保留 + 修复 TC-04 的一次性豁免。
- **`V4-Plan`（两行 Plan 钩子 + 三态 + 豁免）**：在同样修复三态与豁免的前提下，与 `V4` 公平对决 `Plan` 触发词是否还有净增益。
- **`V4-Ultra`（49 字极限压缩版）**：验证能否在砍掉 ~30% 字数后仍保持同等遵循率——直接逼近 `Minimum_Principle` 的下限。
