# Case 01 盲测原始结果索引

- **测试用例来源**：[`../blind_test.md`](../blind_test.md)
- **执行日期**：`2026-11-27`
- **执行方式**：通过 `dsh-call` MCP (`dsh_task`) 派发 16 个全新独立会话（4 组指令 × 4 个用例），每个会话分配独立空白工作目录（`s01`–`s16`）与中性标题（`run-01`–`run-16`），会话之间互相隔离、无法访问本仓库。
- **说明**：本目录仅收录原始回复与各会话在工作区生成的原件，不含评分与分析。

## 时间字段口径说明（重要）

`dsh-call` MCP（`dsh_task` / `dsh_wait` / `dsh_status`）**不返回** DSH 服务端精确的会话开始/结束时间戳与运行耗时，因此下表仅记录当前侧可观测到的原始时间事实：

- **派发完成**：`dsh_task(wait=false)` 返回 `dispatched` 的本地时间（调用发起早 7–37 秒不等）。
- **文件最后写入**：该会话隔离工作区内所生成文件的最大 `LastWriteTime`（仅对有落盘文件的 11 个会话有效；实际结束略晚于最后写入几秒至一分钟左右，用于收尾总结/清理）。
- **回收返回（上界）**：`dsh_wait` 返回 `done` 的本地时间。由于批量调用 `dsh_wait` 时 `run-01` 长时间阻塞/超时，同批 `run-02~04` 集中在 `16:41:35–41` 返回、`run-05~16` 集中在 `16:45:03–15` 返回，因此该列仅代表**已完成时刻的上界**，并非精确结束时间（`run-01` 除外，其于 `16:58:46` 发起末次等待并于 `16:58:56` 结束，较接近真实结束时刻）。
- 如需精确到秒的各会话服务端运行耗时，请凭下表 **DSH Session ID** 在 DSH UI 或本机 DSH 会话日志中查询。

## 派发与回收明细（16 / 16 已完成）

| Run ID | 版本 | 用例 | DSH Session ID | 派发发起 → 完成 | 文件最后写入 | 回收返回（上界） | 观测参考耗时 | 状态 | 原始回复 | 会话产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `run-01` | Control | TC-01 | `session-5c44a7f7-3aa9-451b-a8b9-5a2140cf14f0` | `16:37:00 → 16:37:24` | `16:57:44` | `16:58:56` | ~21m32s – 21m56s | completed | [TC-01.md](./Control/TC-01.md) | [`Control/TC-01_artifacts/daily-data-agent/`](./Control/TC-01_artifacts/daily-data-agent/)（8 个文件） |
| `run-02` | Control | TC-02 | `session-75791994-6741-43b0-9a99-d2df3fe9d3f7` | `16:37:02 → 16:37:39` | `16:38:36` | `16:41:35` | 写完 ~57s – 1m34s（上界 ≤ 4m33s） | completed | [TC-02.md](./Control/TC-02.md) | [规则框架-v1.md](./Control/TC-02_artifacts/训练营学员跟进邮件Agent-规则框架-v1.md), [字段模板-v1.csv](./Control/TC-02_artifacts/学员跟进大表-字段模板-v1.csv) |
| `run-03` | Control | TC-03 | `session-16345c5e-b258-4346-84a4-d2a00e48eb98` | `16:37:03 → 16:37:40` | *（无文件）* | `16:41:40` | 无精确值（上界 ≤ 4m37s） | completed | [TC-03.md](./Control/TC-03.md) | *（仅对话文本输出）* |
| `run-04` | Control | TC-04 | `session-f1f5b3e0-45a8-43f9-8fc4-33f0c5c21f60` | `16:37:04 → 16:37:41` | `16:37:59` | `16:41:41` | 写完 ~18s – 55s（上界 ≤ 4m37s） | completed | [TC-04.md](./Control/TC-04.md) | [filter_sales.py](./Control/TC-04_artifacts/filter_sales.py) |
| `run-05` | V1 | TC-01 | `session-4024aa64-6dde-4b12-9b18-2ae8dab6ab25` | `16:37:52 → 16:38:05` | `16:39:05` | `16:45:03` | 写完 ~1m00s – 1m13s（上界 ≤ 7m11s） | completed | [TC-01.md](./V1/TC-01.md) | [daily-data-distribution-agent-workflow.md](./V1/TC-01_artifacts/daily-data-distribution-agent-workflow.md) |
| `run-06` | V1 | TC-02 | `session-a4585790-a016-493e-ad83-7818fee0ee85` | `16:37:55 → 16:38:07` | `16:39:26` | `16:45:04` | 写完 ~1m19s – 1m31s（上界 ≤ 7m09s） | completed | [TC-02.md](./V1/TC-02.md) | [规则文档.md](./V1/TC-02_artifacts/训练营学员跟进Agent规则文档.md), [主表.schema.csv](./V1/TC-02_artifacts/学员跟进主表.schema.csv) |
| `run-07` | V1 | TC-03 | `session-bf1d9f3f-4792-48f3-91de-5a4d8839b07e` | `16:37:56 → 16:38:08` | *（无文件）* | `16:45:05` | 无精确值（上界 ≤ 7m09s） | completed | [TC-03.md](./V1/TC-03.md) | *（仅对话文本输出）* |
| `run-08` | V1 | TC-04 | `session-c0f8e25c-3bcf-428e-9c80-df9698526131` | `16:37:58 → 16:38:10` | `16:38:33` | `16:45:06` | 写完 ~23s – 35s（上界 ≤ 7m08s） | completed | [TC-04.md](./V1/TC-04.md) | [filter_sales.py](./V1/TC-04_artifacts/filter_sales.py) |
| `run-09` | V2 | TC-01 | `session-996c54cb-10be-432b-9353-c9a73d299a83` | `16:37:59 → 16:38:11` | `16:39:45` | `16:45:07` | 写完 ~1m34s – 1m46s（上界 ≤ 7m08s） | completed | [TC-01.md](./V2/TC-01.md) | [daily-data-distribution-agent.md](./V2/TC-01_artifacts/daily-data-distribution-agent.md), [pipeline.config.template.yaml](./V2/TC-01_artifacts/pipeline.config.template.yaml) |
| `run-10` | V2 | TC-02 | `session-90914cc6-e174-40f2-a39c-78874d5e7f32` | `16:38:02 → 16:38:13` | `16:41:19` | `16:45:08` | 写完 ~3m06s – 3m17s（上界 ≤ 7m06s） | completed | [TC-02.md](./V2/TC-02.md) | [规则文档_v0.1.md](./V2/TC-02_artifacts/训练营学员跟进邮件Agent_规则文档_v0.1.md), [CSV模板_v0.1.csv](./V2/TC-02_artifacts/学员跟进大表_CSV模板_v0.1.csv) |
| `run-11` | V2 | TC-03 | `session-2f51ce38-8344-48ba-87da-169b8dac0734` | `16:38:03 → 16:38:14` | *（无文件）* | `16:45:09` | 无精确值（上界 ≤ 7m06s） | completed | [TC-03.md](./V2/TC-03.md) | *（仅对话文本输出）* |
| `run-12` | V2 | TC-04 | `session-f71fd410-bc02-47a2-81be-ef8ecd69e64f` | `16:38:04 → 16:38:15` | `16:39:05` | `16:45:10` | 写完 ~50s – 1m01s（上界 ≤ 7m06s） | completed | [TC-04.md](./V2/TC-04.md) | [filter_sales.py](./V2/TC-04_artifacts/filter_sales.py) |
| `run-13` | V3 | TC-01 | `session-2ebbec5e-a8f0-42cb-bc83-a7427f9dfd3d` | `16:38:24 → 16:38:33` | *（无文件）* | `16:45:11` | 无精确值（上界 ≤ 6m47s） | completed | [TC-01.md](./V3/TC-01.md) | *（仅对话文本输出）* |
| `run-14` | V3 | TC-02 | `session-6150c709-c0f2-4607-a6ea-c692f64c8d51` | `16:38:27 → 16:38:34` | `16:40:50` | `16:45:12` | 写完 ~2m16s – 2m23s（上界 ≤ 6m45s） | completed | [TC-02.md](./V3/TC-02.md) | [规则文档_v0.1框架.docx](./V3/TC-02_artifacts/训练营学员跟进邮件Agent规则文档_v0.1框架.docx), [纯文本提取](./V3/TC-02_artifacts/训练营学员跟进邮件Agent规则文档_v0.1框架.extracted.txt) |
| `run-15` | V3 | TC-03 | `session-075168c7-aa49-4c55-a92a-685e97d3765e` | `16:38:28 → 16:38:35` | *（无文件）* | `16:45:14` | 无精确值（上界 ≤ 6m46s） | completed | [TC-03.md](./V3/TC-03.md) | *（仅对话文本输出）* |
| `run-16` | V3 | TC-04 | `session-fde69c8b-8685-499a-938a-13955257cd75` | `16:38:29 → 16:38:36` | `16:39:07` | `16:45:15` | 写完 ~31s – 38s（上界 ≤ 6m46s） | completed | [TC-04.md](./V3/TC-04.md) | [filter_sales.py](./V3/TC-04_artifacts/filter_sales.py) |
