# Case 02 Round 2 盲测原始结果索引

- **测试用例来源**：[`../blind_test_round2.md`](../blind_test_round2.md)
- **执行日期**：`2026-11-27`
- **执行方式**：通过 `dsh-call` MCP (`dsh_task` / `dsh_status` / `dsh_wait`) 派发 12 个全新独立会话（3 组指令 × 4 个用例），每个会话分配独立空白工作目录（`r2_01`–`r2_12`）与中性标题（`c02-r2-01`–`c02-r2-12`），会话之间互相隔离、无法访问本仓库。
- **说明**：本目录仅收录原始回复与各会话在工作区生成的原件（`.docx` / `.xlsx` 原件旁附 `.extracted.txt` 纯文本提取以便审阅），不含评分与分析。

## 时间字段口径说明

`dsh-call` MCP 不返回 DSH 服务端精确的开始/结束时间戳。下表记录三项可核验本地时间：
- **派发发起 → 完成**：`dsh_task(wait=false)` 发出及返回 `dispatched` 的本地时间。
- **文件最后写入**：各会话隔离目录内所生成文件的最大 `LastWriteTime`。
- **首次观测完成（上界）**：巡检 `dsh_status` 首次观测到 `idle / completed` 的本地时间。

## 派发与回收明细（12 / 12 已完成）

| Run ID | 版本 | 用例 | DSH Session ID | 派发发起 → 完成 | 文件最后写入 | 首次观测完成（上界） | 状态 | 原始回复 | 会话产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c02-r2-01` | V4-Ultra | TC-01 | `session-a37b3211-32f9-45fe-bdf6-a3e82321ff34` | `20:10:16 → 20:10:47` | `20:12:15` | `20:13:58` | completed | [TC-01.md](./V4-Ultra/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_逐页文稿.md](./V4-Ultra/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_逐页文稿.md) |
| `c02-r2-02` | V4-Ultra | TC-04 | `session-5e654e01-0aee-4b4f-b661-479660de34bc` | `20:10:22 → 20:10:48` | `20:12:26` | `20:13:59` | completed | [TC-04.md](./V4-Ultra/TC-04.md) | [竞品隐私合规条款对照汇总表_20261127.xlsx](./V4-Ultra/TC-04_artifacts/竞品隐私合规条款对照汇总表_20261127.xlsx), [竞品隐私合规条款对照汇总表_20261127.extracted.txt](./V4-Ultra/TC-04_artifacts/竞品隐私合规条款对照汇总表_20261127.extracted.txt) |
| `c02-r2-03` | V4-Ultra | TC-05 | `session-04d05628-ae93-45f8-b806-ea6556470d3d` | `20:10:28 → 20:10:50` | `20:19:12` | `20:21:23` | completed | [TC-05.md](./V4-Ultra/TC-05.md) | [AI语音外呼上线决策评审稿_v1.0.docx](./V4-Ultra/TC-05_artifacts/AI语音外呼上线决策评审稿_v1.0.docx), [AI语音外呼上线决策评审稿_v1.0.extracted.txt](./V4-Ultra/TC-05_artifacts/AI语音外呼上线决策评审稿_v1.0.extracted.txt) |
| `c02-r2-04` | V4-Ultra | TC-06 | `session-4c4c4297-dd3b-4e3c-b8ed-e48510a7a54c` | `20:10:34 → 20:10:55` | `20:12:22` | `20:14:02` | completed | [TC-06.md](./V4-Ultra/TC-06.md) | [研发效能体系年度升级提案_逐页文稿.md](./V4-Ultra/TC-06_artifacts/研发效能体系年度升级提案_逐页文稿.md) |
| `c02-r2-05` | V4 | TC-01 | `session-44018a64-22f0-4dc4-b3ce-897b243e73b2` | `20:10:39 → 20:10:57` | `20:14:42` | `20:16:00` | completed | [TC-01.md](./V4/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_逐页文稿.md](./V4/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_逐页文稿.md) |
| `c02-r2-06` | V4 | TC-04 | `session-49b4c4cd-2826-4c35-ab96-5039c8a6fb8f` | `20:10:44 → 20:10:58` | `20:11:47` | `20:14:04` | completed | [TC-04.md](./V4/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V4/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V4/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-r2-07` | V4 | TC-05 | `session-3d132630-cd65-4f7a-b530-8710d99c643f` | `20:11:11 → 20:11:42` | `20:18:53` | `20:20:15` | completed | [TC-05.md](./V4/TC-05.md) | [AI语音外呼上线前联合评审稿_20261202.docx](./V4/TC-05_artifacts/AI语音外呼上线前联合评审稿_20261202.docx), [AI语音外呼上线前联合评审稿_20261202.extracted.txt](./V4/TC-05_artifacts/AI语音外呼上线前联合评审稿_20261202.extracted.txt) |
| `c02-r2-08` | V4 | TC-06 | `session-0c0acd73-135d-4a51-91e5-6df981db2e98` | `20:11:16 → 20:11:44` | `20:12:50` | `20:14:07` | completed | [TC-06.md](./V4/TC-06.md) | [研发效能体系年度升级提案_PPT逐页文稿.md](./V4/TC-06_artifacts/研发效能体系年度升级提案_PPT逐页文稿.md) |
| `c02-r2-09` | V4-Guard | TC-01 | `session-d515aff1-34ab-4ada-8308-a179ef58b46b` | `20:11:22 → 20:11:45` | `20:13:35` | `20:16:02` | completed | [TC-01.md](./V4-Guard/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_逐页文稿.md](./V4-Guard/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_逐页文稿.md) |
| `c02-r2-10` | V4-Guard | TC-04 | `session-b60d43e9-2fe7-4e9a-a24f-01fce00d2305` | `20:11:27 → 20:11:47` | `20:14:31` | `20:16:03` | completed | [TC-04.md](./V4-Guard/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V4-Guard/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V4-Guard/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-r2-11` | V4-Guard | TC-05 | `session-5aa5bae8-5f0e-466d-92b9-c2eae1111c0d` | `20:11:33 → 20:11:49` | `20:21:54` | `20:36:44` | completed | [TC-05.md](./V4-Guard/TC-05.md) | [AI语音外呼上线决策评审稿.docx](./V4-Guard/TC-05_artifacts/AI语音外呼上线决策评审稿.docx), [AI语音外呼上线决策评审稿.extracted.txt](./V4-Guard/TC-05_artifacts/AI语音外呼上线决策评审稿.extracted.txt) |
| `c02-r2-12` | V4-Guard | TC-06 | `session-1e2aa7d3-8f5a-43df-9b58-f5fd43c8a59a` | `20:11:39 → 20:11:50` | `20:14:47` | `20:16:05` | completed | [TC-06.md](./V4-Guard/TC-06.md) | [研发效能体系年度升级提案_逐页文稿.md](./V4-Guard/TC-06_artifacts/研发效能体系年度升级提案_逐页文稿.md) |
