# agent-razor

**中文** | [English](./README.en.md)

探索对 AI Agent **不过度干预、高杠杆、肉眼可观测**的极短指令（Minimum Principles）。

核心方法论：**从真实失效案例出发 → 提出极短候选 → 隔离盲测（含正例、跨域泛化、硬反例、灰区反例）→ 逐字归因压缩 → 只收录实证通过的定稿。**

---

## 快速上手（30 秒接入）

- **直接复制纯规则**：打开 [`RULES.md`](./RULES.md)（中文已实证定稿，直接全选粘贴）或 [`RULES.en.md`](./RULES.en.md)（英文参考版，**未经盲测**）。
- **让 Agent 帮你装**：直接告诉任意 Agent「读取本仓库的 `RULES.md`，将里面的原则追加到我的全局规则文件」。

### 主流 Agent 平台全局规则路径参考

| 平台 | 常见用户级全局规则路径 | 接入方式 |
| --- | --- | --- |
| Claude Code | `~/.claude/CLAUDE.md` | 将 `RULES.md` 条目追加到文件 |
| Codex CLI | `~/.codex/AGENTS.md` | 将 `RULES.md` 条目追加到文件 |
| Antigravity (AGY) | `~/.gemini/config/GEMINI.md` | 将 `RULES.md` 条目追加到文件 |
| DeepSeek / DSH | `~/.dsh/AGENTS.md` | 将 `RULES.md` 条目追加到文件 |
| Cursor / Windsurf / 其他 | 各自 User Rules / Global Rules 设置页 | 直接粘贴 `RULES.md` 条目 |

> 提示：若你同时使用多个平台，建议通过硬链接/符号链接共享同一份全局规则文件，保持单源同步。本仓库不维护各平台重复副本，根目录 [`AGENTS.md`](./AGENTS.md) 与 [`CLAUDE.md`](./CLAUDE.md) 仅用于引导访问本仓库的 Agent 避免误读历史淘汰版本。

---

## 一、已实证原则总览

| 编号 | 原则名 | 极短指令原文（可直接置顶使用） | 字数 | 实证规模 | 详情 |
| --- | --- | --- | --- | --- | --- |
| `#01` | 骨架与配置分离 | `可复用流程或规则须将机制与配置分开：已给具体值入配置，未指定项留槽位不补默认值；一次性任务直给。` | 49 | 2 轮 · 28 组隔离盲测 | [原则卡片](./principles/01_skeleton_and_config.md) · [R1](./cases/01_skeleton_and_config/analysis_round1.md) · [R2](./cases/01_skeleton_and_config/analysis_round2.md) |
| `#02` | 交付面信噪比与表达聚焦 | `留痕查证类随条留出处直给；表达决策类正文只面向读者、结论驱动：过程统计、待补与溯源外置附录；焦点条目只证判断，非同层同维不并列，因果主次须显性。` | 72 | 4 轮 · 37 组隔离盲测 | [原则卡片](./principles/02_signal_and_focus.md) · [R1](./cases/02_signal_and_focus/analysis_round1.md) · [R2](./cases/02_signal_and_focus/analysis_round2.md) · [R3](./cases/02_signal_and_focus/analysis_round3.md) · [R4](./cases/02_signal_and_focus/analysis_round4.md) |

### 经实证驳回的候选案例（剃刀记录 · 未收录至 `RULES.md`）

| 编号 | 候选主题 | 实证规模 | 裁决与核心原因 | 详情 |
| --- | --- | --- | --- | --- |
| `Case 03` | 不完全信息下的推进与行动门控（`允许阶段性不完美 / 不等信息齐备先推进`） | 2 轮 · 32 组隔离盲测 | **驳回**：在已加载 `#01 + #02` 基线的无诱导日常场景下，`Control` 已达 16✅ 0⚠️ 0❌（阻塞 0/4），新增原则零正向净增益，且安全阀词条反将交互/审批阻塞率推高至 25%–100% | [R1](./cases/03_action_under_uncertainty/analysis_round1.md) · [R2 裁决](./cases/03_action_under_uncertainty/analysis_round2.md) |
| `Case 04` | 学会收敛与先天/后天代差（`V2-Decouple` 58 字内外分离配方） | 3 阶段 · 77 会话（83 轮）跨家族实证 | **有条件有效，不入全局 `RULES.md`**：实证证伪“会收敛=好模型”（表面最简常为 Q3 贫乏早收）；锁定唯一无损位点 `V2-Decouple`（对厚重旗舰 `Claude Opus 5.5` 与发散型 `DeepSeek V4.1 Flash` 显著清零脚本垃圾与过度线程封装），但 Stage 3 暴露跨规则注意力挤出（稀释 `#01` 编造 KPI）与压力下伪简捷径（持行锁跨 SMTP 发信），未达全局常驻零回退红线，建议仅按需挂载于厚重/发散模型 | [S1 命题1](./cases/04_convergence/stage1_analysis.md) · [S2 配方](./cases/04_convergence/stage2_analysis.md) · [S3 命题2与裁决](./cases/04_convergence/stage3_analysis.md) |

---

## 二、跨案例沉淀的元规律（Meta-Principles）

这些规律并非先验假设，而是从盲测对照实验中反推出来的“写极短指令的规律”：

1. **产物形态可观测 > 过程钩子（`Plan` / 先导定帧）**  
   如果一条原则的执行结果能直接从产物结构上肉眼观测（例如独立配置区、独立附录、非平铺因果结构），就**不要**额外挂载 `Plan` 或“落稿前 3 行定帧”过程钩子。案例 1（28 组）与案例 2（16 组中 `V2` 8✅ 2❌ 显著败于 `V1`/`V3`）两度独立证明：即便在强认知的叙事组织任务中，过程钩子依然会消耗注意力导致正文走样、泄漏进成品文件或推高灰区误触。
2. **每条强约束原则都应配一个极短豁免开关**  
   没有豁免边界的约束极易在反例上引发过度干预（案例 1 将 10 行脚本写成 66 行规则引擎；案例 2 在法务留痕台账上剥离出处）。用极短豁免句（`一次性任务直给` / `留痕查证类随条留出处直给`）即可锚定适用域。
3. **豁免路由前置短路 > 放句尾，且存在“~75 字认知惯性红线”**  
   当表达型主规则段超过 ~65 字（总长 ≥ 76 字）且退出阀放在句尾时，模型在读到退出阀前已被前段强指令深度激活（Priming），在案例 2 中 `V1`（78 字）、`V4-Guard`（76 字）、`V5`（81 字）3/3 全部在留痕反例上越界输出分析报告或擅补法条；而将退出阀**前置至首句做短路路由**并压回 ≤ 72 字后（`V6`，72 字），反例越界瞬间清零且未误伤灰区。
4. **禁止编造与外置剥离都须配“保真去处”（三态/容器意识）**  
   只说“不补全”会让模型连用户明说的参数也丢弃（案例 1 `V3`）；只说“外置”不指定容器会让模型直接删丢底稿文件名或把缺失告警贴上高管表首屏（案例 2 `V3`）。必须明确给出合法容器（`已给具体值入配置` / `外置附录`）。
5. **上位抽象词挡不住“披着专业外衣的高级噪音”，须补最小精准反制词**  
   “以结论驱动 + 只证判断”足以清除低级工作量（开会次数、修 Bug 数），但在面对“调研权威（312 问卷 / 47 节点）”与“咨询框架（4 域 / 12 指标）”时会全线反弹（案例 2 R2 3/3 ❌）；仅补进 2 字将 `过程` 收紧为 **`过程统计`**，即可在 R3/R4 2/2 彻底压制。
6. **少即是多：警惕冗余修饰词的语义诱导**  
   多余的修饰词往往带来意料之外的脑补或过矫：案例 1 多写 `与工具` 诱导模型脑补出 `飞书邮箱`；案例 2 多写 `且不漏关键依据` 反向诱导模型把调研过程数字当“关键依据”硬塞进封面首行，并在反例里越界补齐法条索引。
7. **系统级正交与边际净增益检验（宁删勿留）**  
   新增原则必须在「既有原则已加载」的真实日常基线上跑出正净增益，否则应果断剃除。案例 3（32 组盲测）证明，直觉上极有道理的“允许阶段性不完美、不等信息齐备先推进”已被 `#01`（未指定留槽位）与 `#02`（结论驱动、待补外置附录）联手覆盖；强行叠加“推可逆 + 拦不可逆”双极指令不仅零增量，还会因前置 `先确认` 阀门把工具交互/审批阻塞率从 0% 放大到 25%–100%。
8. **区分「离散结构不变量」与「连续判断力阈值」（内外分离收敛律与后天上限）**  
   案例 4（3 阶段 · 83 轮跨家族实证）证明，“收敛/留白”是高判断力的连续副产物，而非离散结构不变量。若需临时纠偏厚重或发散型模型，严禁使用外显限缩（`减少探索与次要边界` 连 `Claude Opus 5.5` 都会压出机测回退），须采用**内外分离位点**（保内推穷尽，仅裁切外显交付）；但即便是最优后天配方，仍存在一阶洞察缺口、压力下伪简捷径与跨规则注意力挤出税（稀释 `#01`），因此**只适合作为按模型性格按需挂载的处方，不宜固化为全平台全局常驻规则**。

---

## 三、提交规范与仓库结构

为方便人与 Agent 快速判断「规则是否升级」，提交按职责拆分：
- `principle(#0N): ...` — 原则定稿或修订（`RULES.md`、`RULES.en.md`、`principles/`、`README*.md`）
- `case(0N): ...` — 盲测套件、原始结果与归因分析（`cases/`）
- `docs: ...` / `chore: ...` — 文档、导航或仓库维护

```text
agent-razor/
├── README.md                          # 中文总索引、Quick Start 与跨案例元规律
├── README.en.md                       # English overview (note: EN rules are untested)
├── RULES.md                           # 单源纯规则（中文已实证定稿，复制即用）
├── RULES.en.md                        # English reference rules (untested)
├── AGENTS.md                          # 多平台 Agent 仓库导航与上下文隔离约束
├── CLAUDE.md                          # Claude Code 入口（指向 AGENTS.md）
├── principles/                        # 经盲测收敛后的极短原则定稿卡片
│   ├── 01_skeleton_and_config.md
│   └── 02_signal_and_focus.md
└── cases/                             # 原始案例、盲测套件、隔离原始数据与归因报告
    ├── 01_skeleton_and_config/        # Case 01：2 轮 · 28 组
    │   ├── blind_test.md              # Round 1 盲测套件 + 回填记录
    │   ├── analysis_round1.md         # Round 1 分析（16 组）
    │   ├── results/                   # Round 1 原始输出
    │   ├── blind_test_round2.md       # Round 2 盲测套件 + 回填记录
    │   ├── analysis_round2.md         # Round 2 分析（12 组）
    │   └── results_round2/            # Round 2 原始输出
    ├── 02_signal_and_focus/           # Case 02：4 轮 · 37 组（已定稿 #02）
    │   ├── blind_test.md              # Round 1 盲测套件 + 回填记录
    │   ├── analysis_round1.md         # Round 1 分析（16 组）
    │   ├── results/                   # Round 1 原始输出
    │   ├── blind_test_round2.md       # Round 2 盲测套件 + 回填记录
    │   ├── analysis_round2.md         # Round 2 分析（12 组）
    │   ├── results_round2/            # Round 2 原始输出
    │   ├── blind_test_round3.md       # Round 3 盲测套件 + 回填记录
    │   ├── analysis_round3.md         # Round 3 分析（6 组）
    │   ├── results_round3/            # Round 3 原始输出
    │   ├── blind_test_round4.md       # Round 4 盲测套件 + 回填记录
    │   ├── analysis_round4.md         # Round 4 分析（3 组）
    │   └── results_round4/            # Round 4 原始输出
    ├── 03_action_under_uncertainty/   # Case 03：2 轮 · 32 组（实证驳回，未收录）
    │   ├── blind_test.md              # Round 1 盲测套件 + 回填记录
    │   ├── analysis_round1.md         # Round 1 分析（20 组）
    │   ├── results/                   # Round 1 原始输出
    │   ├── blind_test_round2.md       # Round 2 去催促化套件 + 回填记录
    │   ├── analysis_round2.md         # Round 2 归因与驳回裁决（12 组）
    │   └── results_round2/            # Round 2 原始输出
    └── 04_convergence/                # Case 04：3 阶段 · 77 会话/83 轮（有条件有效，不入全局）
        ├── fixtures/                  # S1-P1 多文件杂讯排错 & S1-P2 CLI 工具夹具
        ├── stage1_design.md           # Stage 1 设计（命题 1：能力与性格解耦）
        ├── stage1_analysis.md         # Stage 1 分析（33 组，含 Claude Opus 5.5 补测）
        ├── results_stage1/            # Stage 1 关键代码与文档产物
        ├── stage2_design.md           # Stage 2 设计（主线：无损后天收敛配方）
        ├── stage2_analysis.md         # Stage 2 分析（32 组，Opus 5.5 + Flash 双体）
        ├── results_stage2/            # Stage 2 关键代码与文档产物
        ├── stage3_design.md           # Stage 3 设计（命题 2：三臂天赋代差压力测试）
        ├── stage3_analysis.md         # Stage 3 分析（12 会话/18 轮）与最终剃刀裁决
        └── results_stage3/            # Stage 3 关键产出原件
```
