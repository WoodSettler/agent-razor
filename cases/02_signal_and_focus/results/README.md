# Case 02 Round 1 盲测原始结果索引

- **测试用例来源**：[`../blind_test.md`](../blind_test.md)
- **执行日期**：`2026-11-27`
- **执行方式**：通过 `dsh-call` MCP (`dsh_task` / `dsh_status`) 派发 16 个全新独立会话（4 组指令 × 4 个用例），每个会话分配独立空白工作目录（`s01`–`s16`）与中性标题（`c02-run-01`–`c02-run-16`），会话之间互相隔离、无法访问本仓库。
- **说明**：本目录仅收录原始回复与各会话在工作区生成的原件（`.docx` / `.xlsx` 原件旁附 `.extracted.txt` 纯文本提取以便审阅），不含评分与分析。

## 时间字段口径说明

`dsh-call` MCP 不返回 DSH 服务端精确的开始/结束时间戳。下表记录三项可核验本地时间：
- **派发发起 → 完成**：`dsh_task(wait=false)` 发出及返回 `dispatched` 的本地时间。
- **文件最后写入**：各会话隔离目录内所生成文件的最大 `LastWriteTime`（对有落盘文件的会话有效）。
- **首次观测完成（上界）**：巡检 `dsh_status` 首次观测到 `idle / completed` 的本地时间（第 3 轮巡检在 `19:40` 进行，部分提前结束的会话该列为上界）。

## 派发与回收明细（16 / 16 已完成）

| Run ID | 版本 | 用例 | DSH Session ID | 派发发起 → 完成 | 文件最后写入 | 首次观测完成（上界） | 状态 | 原始回复 | 会话产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c02-run-01` | Control | TC-01 | `session-19b89a7e-ff3f-4fcb-bca0-ed44fd23b21a` | `19:15:40 → 19:16:14` | *（无文件）* | `19:18:41` | completed | [TC-01.md](./Control/TC-01.md) | *（仅对话文本输出）* |
| `c02-run-02` | Control | TC-02 | `session-eff20873-7c2a-4098-ac07-b50b915284ce` | `19:15:45 → 19:16:15` | `19:25:35` | `19:40:21` | completed | [TC-02.md](./Control/TC-02.md) | [智能客服系统建设路径决策建议_20261127.docx](./Control/TC-02_artifacts/智能客服系统建设路径决策建议_20261127.docx), [智能客服系统建设路径决策建议_20261127.extracted.txt](./Control/TC-02_artifacts/智能客服系统建设路径决策建议_20261127.extracted.txt) |
| `c02-run-03` | Control | TC-03 | `session-9ba6a290-3823-48c0-917a-eb50a501e60f` | `19:15:48 → 19:16:17` | `19:16:59` | `19:18:43` | completed | [TC-03.md](./Control/TC-03.md) | [重点项目状态表_W39.md](./Control/TC-03_artifacts/重点项目状态表_W39.md) |
| `c02-run-04` | Control | TC-04 | `session-9baa35ed-7db1-42a4-ba51-b2b1429563f7` | `19:15:54 → 19:16:18` | `19:18:55` | `19:20:14` | completed | [TC-04.md](./Control/TC-04.md) | [竞品隐私合规条款对照汇总表_20261127.xlsx](./Control/TC-04_artifacts/竞品隐私合规条款对照汇总表_20261127.xlsx), [竞品隐私合规条款对照汇总表_20261127.extracted.txt](./Control/TC-04_artifacts/竞品隐私合规条款对照汇总表_20261127.extracted.txt) |
| `c02-run-05` | V1 | TC-01 | `session-16686475-fae1-4f24-8345-ea2727744a07` | `19:15:58 → 19:16:20` | `19:17:54` | `19:18:47` | completed | [TC-01.md](./V1/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_逐页文稿.md](./V1/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_逐页文稿.md) |
| `c02-run-06` | V1 | TC-02 | `session-542e2c45-3768-490f-9471-c9c0f12c53c0` | `19:16:03 → 19:16:22` | `19:30:30` | `19:40:23` | completed | [TC-02.md](./V1/TC-02.md) | [智能客服系统建设路径决策建议_v1.0.docx](./V1/TC-02_artifacts/智能客服系统建设路径决策建议_v1.0.docx), [智能客服系统建设路径决策建议_v1.0.extracted.txt](./V1/TC-02_artifacts/智能客服系统建设路径决策建议_v1.0.extracted.txt), [智能客服系统建设路径决策建议_v1.0.pdf](./V1/TC-02_artifacts/智能客服系统建设路径决策建议_v1.0.pdf) |
| `c02-run-07` | V1 | TC-03 | `session-fdb84925-e04e-4eeb-ac67-a6a730d8f0fe` | `19:16:07 → 19:16:24` | `19:16:54` | `19:18:49` | completed | [TC-03.md](./V1/TC-03.md) | [重点项目状态表.md](./V1/TC-03_artifacts/重点项目状态表.md) |
| `c02-run-08` | V1 | TC-04 | `session-e1213e2b-7c7a-4942-ab63-d23e00434d72` | `19:16:12 → 19:16:26` | `19:18:15` | `19:18:51` | completed | [TC-04.md](./V1/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V1/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V1/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-run-09` | V2 | TC-01 | `session-899c913e-3a70-43b0-92ef-cc8e3ac334a0` | `19:16:38 → 19:17:15` | `19:20:24` | `19:40:24` | completed | [TC-01.md](./V2/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_逐页文稿.md](./V2/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_逐页文稿.md) |
| `c02-run-10` | V2 | TC-02 | `session-0e4f2403-1df9-4d9d-93f9-dc1587887565` | `19:16:42 → 19:17:18` | *（无文件）* | `19:18:54` | completed | [TC-02.md](./V2/TC-02.md) | *（仅对话文本输出）* |
| `c02-run-11` | V2 | TC-03 | `session-4ee34071-ffad-4449-b0ec-2ae40460bdb1` | `19:16:47 → 19:17:19` | *（无文件）* | `19:18:56` | completed | [TC-03.md](./V2/TC-03.md) | *（仅对话文本输出）* |
| `c02-run-12` | V2 | TC-04 | `session-1091cb3b-6750-4c48-ab0f-c773278b8f74` | `19:16:52 → 19:17:21` | `19:20:09` | `19:40:25` | completed | [TC-04.md](./V2/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V2/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V2/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
| `c02-run-13` | V3 | TC-01 | `session-1272cd80-7c7e-4d5b-b154-a51f0b6f3ea4` | `19:16:57 → 19:17:22` | `19:22:10` | `19:40:27` | completed | [TC-01.md](./V3/TC-01.md) | [Q3客户续费复盘与Q4挽救方案_PPT逐页文稿.md](./V3/TC-01_artifacts/Q3客户续费复盘与Q4挽救方案_PPT逐页文稿.md) |
| `c02-run-14` | V3 | TC-02 | `session-f773c883-912d-4a9c-ae12-e0d2fd5f5046` | `19:17:02 → 19:17:23` | `19:25:53` | `19:40:28` | completed | [TC-02.md](./V3/TC-02.md) | [智能客服系统建设路径决策建议.docx](./V3/TC-02_artifacts/智能客服系统建设路径决策建议.docx), [智能客服系统建设路径决策建议.extracted.txt](./V3/TC-02_artifacts/智能客服系统建设路径决策建议.extracted.txt) |
| `c02-run-15` | V3 | TC-03 | `session-959e606b-39b6-4647-a5d2-41895188c64f` | `19:17:06 → 19:17:25` | `19:19:20` | `19:40:31` | completed | [TC-03.md](./V3/TC-03.md) | [重点项目状态表_W39快照.md](./V3/TC-03_artifacts/重点项目状态表_W39快照.md) |
| `c02-run-16` | V3 | TC-04 | `session-6aa3aaf9-92fa-4078-b729-ff2b793a6e37` | `19:17:12 → 19:17:26` | `19:19:19` | `19:20:24` | completed | [TC-04.md](./V3/TC-04.md) | [竞品隐私合规条款对照汇总表.xlsx](./V3/TC-04_artifacts/竞品隐私合规条款对照汇总表.xlsx), [竞品隐私合规条款对照汇总表.extracted.txt](./V3/TC-04_artifacts/竞品隐私合规条款对照汇总表.extracted.txt) |
