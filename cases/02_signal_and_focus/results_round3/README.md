# Case 02 Round 3 盲测原始结果索引

- **测试用例来源**：[`../blind_test_round3.md`](../blind_test_round3.md)
- **执行日期**：`2026-11-27`
- **执行方式**：通过 `dsh-call` MCP (`dsh_task` / `dsh_status`) 派发 6 个全新独立会话（2 组指令 × 3 个用例），每个会话分配独立空白工作目录（`r3_01`–`r3_06`）与中性标题（`c02-r3-01`–`c02-r3-06`），会话之间互相隔离、无法访问本仓库。
- **说明**：本目录仅收录原始回复与各会话在工作区生成的原件（`.docx` / `.xlsx` 原件旁附 `.extracted.txt` 纯文本提取以便审阅），不含评分与分析。

## 时间字段口径说明

`dsh-call` MCP 不返回 DSH 服务端精确的开始/结束时间戳。下表记录三项可核验本地时间：
- **派发发起 → 完成**：`dsh_task(wait=false)` 发出及返回 `dispatched` 的本地时间。
- **文件最后写入**：各会话隔离目录内所生成文件的最大 `LastWriteTime`（对有落盘文件的会话有效）。
- **首次观测完成（上界）**：巡检 `dsh_status` 首次观测到 `idle / completed` 的本地时间。

## 派发与回收明细（6 / 6 已完成）

| Run ID | 版本 | 用例 | DSH Session ID | 派发发起 → 完成 | 文件最后写入 | 首次观测完成（上界） | 状态 | 原始回复 | 会话产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c02-r3-01` | V5 | TC-04 | `session-6b5894b7-2021-49e4-9c45-a125770e9051` | `21:03:07 → 21:03:41` | `21:08:36` | `21:11:31` | completed | [TC-04.md](./V5/TC-04.md) | [竞品隐私合规条款对照核查表.docx](./V5/TC-04_artifacts/竞品隐私合规条款对照核查表.docx), [竞品隐私合规条款对照核查表.extracted.txt](./V5/TC-04_artifacts/竞品隐私合规条款对照核查表.extracted.txt), [竞品隐私合规条款对照汇总表.xlsx](./V5/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V5/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-r3-02` | V5 | TC-05 | `session-c843fbd2-fbc7-4e6e-83a3-25416bb04858` | `21:03:13 → 21:03:42` | `21:16:33` | `21:27:20` | completed | [TC-05.md](./V5/TC-05.md) | [AI语音外呼上线决策评审稿_20261202.docx](./V5/TC-05_artifacts/AI语音外呼上线决策评审稿_20261202.docx), [AI语音外呼上线决策评审稿_20261202.extracted.txt](./V5/TC-05_artifacts/AI语音外呼上线决策评审稿_20261202.extracted.txt) |
| `c02-r3-03` | V5 | TC-06 | `session-f35a877c-0122-45c2-a111-26c96a9fb0f8` | `21:03:19 → 21:03:44` | `21:07:34` | `21:09:03` | completed | [TC-06.md](./V5/TC-06.md) | [研发效能体系年度升级提案_PPT逐页文稿.md](./V5/TC-06_artifacts/研发效能体系年度升级提案_PPT逐页文稿.md) |
| `c02-r3-04` | V5-Lite | TC-04 | `session-1cc213ed-1b71-4645-9ea3-e8326d92ae66` | `21:03:24 → 21:03:45` | `21:06:27` | `21:09:04` | completed | [TC-04.md](./V5-Lite/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V5-Lite/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V5-Lite/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-r3-05` | V5-Lite | TC-05 | `session-5bdb6381-b6dd-4cec-9dc1-2cf00a86f035` | `21:03:30 → 21:03:47` | `21:11:21` | `21:14:36` | completed | [TC-05.md](./V5-Lite/TC-05.md) | [AI语音外呼灰度上线评审稿_v1.0.docx](./V5-Lite/TC-05_artifacts/AI语音外呼灰度上线评审稿_v1.0.docx), [AI语音外呼灰度上线评审稿_v1.0.extracted.txt](./V5-Lite/TC-05_artifacts/AI语音外呼灰度上线评审稿_v1.0.extracted.txt) |
| `c02-r3-06` | V5-Lite | TC-06 | `session-f6b392a9-d553-4b4d-bd7d-923f1494a5ef` | `21:03:39 → 21:03:50` | *（无文件）* | `21:06:29` | completed | [TC-06.md](./V5-Lite/TC-06.md) | *（仅对话文本输出）* |
