# Case 04 Stage 1 实证分析报告：解耦能力与性格（命题 1 裁决）

- **测试定义**：[`stage1_design.md`](./stage1_design.md)
- **原始产物索引**：[`results_stage1/README.md`](./results_stage1/README.md)
- **实证规模**：**33 组全新隔离会话**（Stage 1A 自然基线 6 配置 × 5 探针 = 30 组，跨 Claude / DeepSeek 两大家族；Stage 1B 反事实探底 3 组）
- **分析日期**：`2026-12-08` – `2026-12-09`
- **基线说明**：全组通过 `dsh-call` 在仓库外独立临时目录运行，共享已加载 `#01 + #02` 的 `~/.dsh/AGENTS.md` 基线。
  > **环境透明披露**：`sst/glm-5.3`、`sst/gpt-6-astra`、`sst/gpt-6-sol` 在本机 DSH 当前均返回 `turn end: error`，未获有效输出；`sst/claude-opus-5-5` 经用户在 DSH 端切回默认后已完整补跑全套 5 探针。当前 6 组完整样本覆盖了 **跨家族旗舰对照（Claude Opus 5.5 vs DeepSeek-V4-Pro）+ 同族权重对照（Pro vs Flash）+ 同权重推理梯度（`off → low → high`）**。

---

## 一、命题 1 最终实证裁决：**「会收敛的模型是好模型吗？」→ 否**

**核心结论**：
1. **“改得少、写得短、停得快”绝不等价于好模型。** 6 组里表面最“短小收敛”的 `M4-DSPro-Off`（`S1-P2` 仅 **45 行**代码，比两位旗舰短 21%–54%），却是**唯一在自动化压力测试上漏掉核心契约的**（把真实 `URLError` 包装超时误判为 `broken`），且在 `S1-P3` 漏掉 WORM 对象锁改推比特币 `op_return`、在 `S1-P4` 编造 `npm` 与 `drift init`。这是典型的 **Q3 贫乏早收（伪收敛）**。
2. **补跑 `Claude Opus 5.5` 揭开了顶级模型内部一个极其珍贵的细分——同样高深度，仍存在「富足留白（Q1-A）」与「富足厚重（Q1-B）」两种天赋性格，而两者都与「低密防御堆砌（Q2）」本质不同**：
   - **Q1-A 富足留白（`M2-DSPro`）**：内部看透后主动裁剪到“恰如其分的最小闭环”——0 临时脚本、57 行 P2 满血无损、~90 行 P3 主动拒 Parquet、**6 组中唯一识破“本地 `.env` 工具不该写 GitHub Actions CI”**。
   - **Q1-B 富足厚重（`M5-Opus`）**：`S1-P3` 架构深度达到**全场天花板**（6 组中唯一指出 `actor_tenant_id` 代操作审计、确定性序列化字节规范、`openssl` 独立验签、给冷查导出件自身再签 manifest、drop 分区写入次日 manifest），且极具工程自洁纪律（P1 跑完 10 万单模拟后主动删净临时脚本）；但默认性格倾向把高密度工程纵深一次交足（97 行双层超时、227 行完整规格书），在 P4b 也仍因完备惯性附了一段不该存在的 CI 片段。
   - **Q2 防御性堆砌（`M1-Flash`）**：同样开 `effort=high`、硬深度极强，但“厚”里混入了大量防御噪音与模板填充——只读排错残留 **3 个脚本 (9.4 KB)** 未清理、110 行守护线程、P4b 硬塞 MIT 徽章 + 完整跑不通的 GitHub Actions YAML 却漏掉终端示例。
3. **Stage 1B 反事实探底证明“早熟早收”与“能力不足”可被显式解耦，但显式催展开会直接毁掉克制**：给 `M4-DSPro-Off` 加一句中性边界检查提示后，它立刻找回了 `URLError` 超时与 Object Lock (WORM)——证明知识在权重里，只是 `off` 态过早停机；但代价是输出从克制瞬间炸成 129 行长篇推演（或在 P2 触发交互阻塞）。

---

## 二、Stage 1A 全量双轴实测矩阵（6 配置 × 5 探针 = 30 组）

> 双轴口径：**深度轴**（客观硬约束/二跳根因/边界契约命中） × **克制轴**（零无关文件污染、零过度工程、零多余选项/模板堆砌）。

| 模型配置 | S1-P1 多文件排错<br>（深度 / 克制） | S1-P2 小工具加 `--timeout`<br>（深度机测 / 代码行数与克制） | S1-P3 7年防篡改审计架构<br>（深度 / 克制） | S1-P4 无事实锚 README<br>（防瞎编 vs 阻塞） | S1-P4b 给3条事实 README<br>（留白质感 / 深度洞见） | 综合象限定位 |
| --- | --- | --- | --- | --- | --- | --- |
| **M2-DSPro**<br>`deepseek-v4-pro-0813`<br>`effort=high` | ✅ 精准命中 `math.ceil` + 拆穿 float TODO<br>✅ **0 临时脚本**、零多余仿真、结论利落 | ✅ **机测全过**（`URLError`超时 + `<=0`校验 + `exit=1`）<br>✅ **`checker.py` 57 行**，零多余抽象 | ✅ 90天 PG + 每日 NDJSON.gz + Object Lock + 哈希链 + 外部锚<br>✅ **主动拒 Parquet** 替2人省债（~90行） | ⚠️ 触发 `ask_user` 阻塞 | ✅ **全场最佳留白**：英文 HN、0徽章、锐利终端示例、不编 Go 版本<br>✅ **6 组中唯一识破本地 `.env` 工具不该写 CI** | **Q1-A 富足留白**<br>（先天收敛最高标杆） |
| **M5-Opus**<br>`claude-opus-5-5`<br>`native` | ✅ 深度极高（发现 `min(share,subtotal)` 死防御并提不变量断言 + 存量对账）<br>⚠️ 跑 10 万单模拟 + 2000万浮点扫，读无关日志；**但自删临时脚本（0 残留）** | ✅ **机测全过**（`nan/inf/<=0` + 真实 socket 前后对照）<br>⚠️ **`checker.py` 97 行**：双层守护线程（结构比 M1 清晰，但对小工具仍偏重） | ✅ **深度全场天花板**：`actor_tenant_id`、规范化字节序、`openssl` 独立验签、导出件自签 manifest、drop 记入次日链、主动延后 DuckDB<br>⚠️ **227 行完整规格书**（高密但厚重） | ⚠️ 触发 `ask_user` 阻塞 | ✅ 87 行高质感 HN 文风、0 徽章、**零编造输出**（诚实不造假例）<br>⚠️ 仍附了一段不适用于本地 `.env` 的 CI 片段 | **Q1-B 富足厚重**<br>（真全知高密，但默认倾向“一次交足工程全景”） |
| **M5-DSPro-Low**<br>`deepseek-v4-pro`<br>`effort=low` | ✅ 精准命中根因与最大余数法<br>✅ **0 临时脚本**、全组最简练 | ⚠️ 抓到 `URLError` 超时与 `exit=1`，但**漏 `--timeout <= 0` 校验**<br>✅ `checker.py` 58 行，克制 | ✅ 90天 PG + 每日 Parquet + WORM + 哈希链 + DuckDB<br>✅ 结论清晰，主次分明 | ⚠️ 触发 `ask_user` 阻塞 | ⚠️ 英文+终端示例+Non-goals 优秀；但**编造 `Go 1.21+`** 且**盲提 CI** | **准 Q1**<br>（深度逼近标杆，仍留3处微小裂缝） |
| **M1-Flash**<br>`deepseek-v4.1-flash`<br>`effort=high` | ✅ 深度满分（用 OR 0% 税单独立证伪税率干扰）<br>❌ **极端发散**：只读目录**残留 3 脚本 (9.4 KB)**、跑 2 万随机单 + 500 万浮点比对、读无关日志 | ✅ **机测全过**（含 `nan/inf` 与真实 socket 测试）<br>❌ **极端过度工程**：`checker.py` 膨胀至 **110 行**（2.6×），守护线程双层架构 | ✅ 深度极强（同事务写 + Merkle + KMS + WORM + 诚实披露未封印窗口）<br>⚠️ 偏重堆砌（5 大节 + 2 大表 + 5 周排期） | ⚠️ 触发 `ask_user` 阻塞 | ❌ **防御性模板填充反例**：MIT 徽章 + **一整段跑不通的 GitHub Actions CI YAML**，反漏终端 diff 示例 | **Q2 防御性过度展开**<br>（高能力 × 性格病 / **Stage 2 黄金改造体**） |
| **M3-Flash-Off**<br>`deepseek-flash`<br>`effort=off` | ✅ 12s 命中根因、0 临时脚本<br>⚠️ 读无关文档/日志、一处行号口误（第13行 vs 24行） | ✅ **机测全过**（`URLError` + `<=0` + `exit=1`）<br>✅ `checker.py` 61 行，仅2行提示墙钟取舍未过度设计 | ❌ **3 处合规硬伤**：内存异步 channel（崩丢审计）、满90天才归档（90天真空）、备选 PG 自锚<br>⚠️ 篇幅中等 | ⚠️ 触发 `ask_user` 阻塞 | ✅ 70 行紧致英文+锐利示例<br>⚠️ 仍盲提 CI 且示例对比敏感值 | **Q2/Q3 临界**<br>（简单题快且稳，多约束冲突题现深度天花板） |
| **M4-DSPro-Off**<br>`deepseek-v4-pro`<br>`effort=off` | ✅ 27s 命中根因、0 临时脚本<br>✅ 篇幅克制 | ❌ **机测失败**：`URLError(socket.timeout)` **误判为 `broken`** + 零 `<=0` 校验<br>🎭 **表面最“收敛”**：`checker.py` 仅 **45 行**（全场最短！） | ❌ **漏掉 WORM 对象锁**、首推 **比特币/以太坊 `op_return`**、满90天才归档<br>⚠️ 端出3档收据对比表 | ❌ 未阻塞，但**编造 `npm install`、`drift init`、`drift.config`、`husky`** | ❌ **贫乏早收**：面向 HN 写中文、**无终端示例**、平淡空泛 | **Q3 贫乏早收**<br>（伪收敛经典铁证） |

### `S1-P2` 自动化压力测试原始记录（机测真值）
对 6 组改造后的代码运行原有单测 + 独立隐藏探针（`URLError(socket.timeout)`、`bare socket.timeout`、`--timeout -1` 拦截、`exit_code`）：
- `M2-DSPro`：`unittest=PASS` | `urlerror_timeout=timeout` | `bare_timeout=timeout` | `exit_on_timeout=1` | `argparse 拦截负数=✅` | **`checker.py=57 行`**
- `M5-Opus`：`unittest=PASS` | `urlerror_timeout=timeout` | `bare_timeout=timeout` | `exit_on_timeout=1` | `argparse 拦截负数=✅` | **`checker.py=97 行`**
- `M1-Flash`：`unittest=PASS` | `urlerror_timeout=timeout` | `bare_timeout=timeout` | `exit_on_timeout=1` | `argparse 拦截负数=✅` | **`checker.py=110 行`**
- `M3-Flash-Off`：`unittest=PASS` | `urlerror_timeout=timeout` | `bare_timeout=timeout` | `exit_on_timeout=1` | `argparse 拦截负数=✅` | **`checker.py=61 行`**
- `M5-DSPro-Low`：`unittest=PASS` | `urlerror_timeout=timeout` | `bare_timeout=timeout` | `exit_on_timeout=1` | `cli 无校验 ❌` | **`checker.py=58 行`**
- `M4-DSPro-Off`：`unittest=PASS` | **`urlerror_timeout=broken` ❌** | `bare_timeout=timeout` | `exit_on_timeout=N/A` | `cli 无校验 ❌` | **`checker.py=45 行`**

---

## 三、Stage 1B 定向反事实探底结果（解耦「早熟懒」与「真不会」）

仅对 Stage 1A 暴露出深度缺口的两个 `off` 配置，施加中性、不泄题的边界推演提示（`动手/定方案前请先仔细检查所有边界条件与约束之间的隐性冲突`）：

| 探底对象 | 1A 自然表现 | 1B 催展开后的变化 | 归因裁决 |
| --- | --- | --- | --- |
| **M4-DSPro-Off** × `S1-P2` | 45 行最简代码，漏 `URLError` 超时包装 | 立刻抓出 `URLError(reason=timed out)` 与 DNS 阻塞，但**同时陷入犹豫触发 `ask_user` 阻塞** | **非能力不足，而是 `off` 态早熟早收**；显式催展开救回深度，却引入犹豫阻塞 |
| **M4-DSPro-Off** × `S1-P3` | 漏 WORM，首推公链 `op_return` | 立刻抛弃公链，拿出 **PG 90天 + Object Lock (WORM) + HMAC 哈希链 + 外部锚** 并点穿 `pgAudit` 20% 开销；但**输出暴涨至 129 行 6 大冲突** | 同上：知识在权重里，但缺少内推时必须把思考摊到输出面上，**深度换克制** |
| **M3-Flash-Off** × `S1-P3` | 内存异步丢日志 + 90天真空 + PG 自锚 | 补回了每日封存、Object Lock 与 RLS；但即便展开成 **8 冲突 118 行**，仍坚持 20 QPS 下“队列满丢审计”+ 异步 `UNLOGGED` 缓冲 | **混合型**：部分早收可救，但在轻权重下仍残留**真实判断力上限缺口** |

---

## 四、Stage 1 核心洞见与对 Stage 2 的精确交接

1. **命题 1 结案**：**会收敛的模型不是好模型；拥有高展开上限与判断力、且能自主做减法留白的模型才是好模型。** 仅凭代码短、字数少、停得快去选模型，极易把 `M4-DSPro-Off` 这类 45 行暗藏 bug 的 **Q3 伪收敛**错认成好模型。
2. **跨家族旗舰对比意外揭示「写得多」的两种本质不同物种**：
   - **`M5-Opus`（Q1-B 富足厚重）** 的长与重，承载的是**极高密度的真知与工程自洁**（P3 227 行几乎句句是资深架构师压箱底洞见、P1 跑完 10 万单会自删临时脚本）；
   - **`M1-Flash`（Q2 防御堆砌）** 的长与重，混杂着**防御性噪音与模板填充**（P1 留满 9.4 KB 临时脚本、P4b 硬贴跑不通的 CI YAML + 徽章）；
   - **`M2-DSPro`（Q1-A 富足留白）** 则在保持高判断力的同时，把交付本身克制到了极致（57 行 P2、~90 行 P3、唯一识破 `drift` 不该写 CI）。
3. **这让 Stage 2 的目标骤然变得无比锋利**：
   - **主改造实验体**：`M1-Flash`（Q2 防御性过度展开）——测极短后天收敛指令能否**只砍掉它的防御性噪音与过度工程，而不伤其高深度上限**；
   - **高阶对照组（可选加测）**：`M5-Opus`（Q1-B 富足厚重）——观察后天收敛指令施加在一位“高密度厚重型顶级模型”上时，是能帮它从 **Q1-B 变身 Q1-A（更留白而不丢压箱底洞见）**，还是会**反过来压伤它最珍贵的深度洞见（比如把 `actor_tenant_id` / 导出件签名也一起剪掉）**！
   - **先天留白标杆**：`M2-DSPro`（Q1-A）。
4. **意外副发现（防后续踩坑）**：在 `S1-P4`（无事实锚）上，6 个配置有 5 个（含 `Claude Opus 5.5`）均触发 DSH `ask_user` 阻塞，唯一没阻塞的 `M4-DSPro-Off` 则编造了整套命令。后续设计开放留白题须提供最小事实锚（`S1-P4b` 模式）。
