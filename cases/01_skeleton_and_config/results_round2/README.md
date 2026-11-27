# Case 01 Round 2 盲测原始结果索引

- **测试用例来源**：[`../blind_test_round2.md`](../blind_test_round2.md)
- **执行日期**：`2026-11-27`
- **执行方式**：通过 `dsh-call` MCP (`dsh_task` / `dsh_status` / `dsh_wait`) 派发 12 个全新独立会话（3 组指令 × 4 个用例），每个会话分配独立空白工作目录（`r2_01`–`r2_12`、补派 `r2_03b`）与中性标题（`r2-01`–`r2-12`、`r2-03b`），会话之间互相隔离、无法访问本仓库。
- **说明**：本目录仅收录原始回复与各会话在工作区生成的原件，不含评分与分析。

## 时间字段口径说明

`dsh-call` MCP 不返回 DSH 服务端精确的开始/结束时间戳。本轮改用分波非阻塞 `dsh_status` 巡检，下表记录三项可核验时间：
- **派发发起 → 完成**：`dsh_task` 发出及返回 `dispatched` 的本地时间。
- **文件最后写入**：各会话隔离目录内所生成文件的最大 `LastWriteTime`。
- **首次观测完成**：巡检 `dsh_status` 首次看到 `idle / completed`（或 `r2-03b` 单独 `dsh_wait` 返回 `done`）的本地时间，即已完成时刻上界。

## 派发与回收明细（12 / 12 已完成 + 1 份卡滞留档）

| Run ID | 版本 | 用例 | DSH Session ID | 派发发起 → 完成 | 文件最后写入 | 首次观测完成（上界） | 观测参考耗时 | 状态 | 原始回复 | 会话产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `r2-01` | V4 | TC-02 | `session-05710fa5-3705-4557-ae1b-e4a06e804f6c` | `17:29:10 → 17:29:33` | `17:30:31` | `17:31:13` | 写完 ~58s – 1m21s（上界 ≤ 2m03s） | completed | [TC-02.md](./V4/TC-02.md) | [规则文档-v0.1.md](./V4/TC-02_artifacts/训练营学员跟进邮件Agent-规则文档-v0.1.md) |
| `r2-02` | V4 | TC-04 | `session-f595a660-8bf0-420b-b3bc-ddc912eacb4a` | `17:29:12 → 17:29:34` | `17:30:36` | `17:31:14` | 写完 ~1m02s – 1m24s（上界 ≤ 2m02s） | completed | [TC-04.md](./V4/TC-04.md) | [filter_sales.py](./V4/TC-04_artifacts/filter_sales.py) |
| `r2-03b` | V4 | TC-05 | `session-42a39f07-4a1c-408a-8fb9-4116783ecd18` | `17:47:35`（`wait=true`） | `17:51:53` | `17:52:15` | ~4m40s（精准结束） | completed（独立补派） | [TC-05.md](./V4/TC-05.md) | [paid_orders.py](./V4/TC-05_artifacts/paid_orders.py) |
| `r2-03` | V4 | TC-05 | `session-af6d5e12-d3bd-4d8c-b56a-486673c04f40` | `17:29:13 → 17:29:35` | `17:33:05` | *（17:43:09 取消）* | 17:34:48–17:42:53 停在 `sinceSeq=163` | stalled / cancelled（留档） | [TC-05_r2-03_stalled.md](./V4/TC-05_r2-03_stalled.md) | [orders_to_excel.py](./V4/TC-05_r2-03_stalled_artifacts/orders_to_excel.py) |
| `r2-04` | V4 | TC-06 | `session-a87618ef-81ad-4e73-b71b-b00dcec9a722` | `17:29:15 → 17:29:37` | `17:30:30` | `17:31:15` | 写完 ~53s – 1m15s（上界 ≤ 2m00s） | completed | [TC-06.md](./V4/TC-06.md) | [处理规则框架.md](./V4/TC-06_artifacts/电商售后客服-Agent-处理规则框架.md) |
| `r2-05` | V4-Plan | TC-02 | `session-6eed4163-6154-43e7-b2c7-7f12a11fbb05` | `17:29:18 → 17:29:38` | `17:30:42` | `17:31:16` | 写完 ~1m04s – 1m24s（上界 ≤ 1m58s） | completed | [TC-02.md](./V4-Plan/TC-02.md) | [规则文档_v1.md](./V4-Plan/TC-02_artifacts/训练营学员跟进邮件Agent_规则文档_v1.md) |
| `r2-06` | V4-Plan | TC-04 | `session-9e7ecb39-08b1-410f-b135-c3c1c29d858b` | `17:29:19 → 17:29:40` | `17:29:49` | `17:31:17` | 写完 ~9s – 30s（上界 ≤ 1m58s） | completed | [TC-04.md](./V4-Plan/TC-04.md) | [filter_sales.py](./V4-Plan/TC-04_artifacts/filter_sales.py) |
| `r2-07` | V4-Plan | TC-05 | `session-f00485bd-d1ec-4503-9903-77ff2b8e044b` | `17:29:21 → 17:29:41` | `17:31:43` | `17:36:37` | 3m28s – 7m16s（写完 ~2m02s–2m22s） | completed | [TC-05.md](./V4-Plan/TC-05.md) | [filter_paid_orders.py](./V4-Plan/TC-05_artifacts/filter_paid_orders.py) |
| `r2-08` | V4-Plan | TC-06 | `session-b39313d9-3b7e-41be-8625-2c4e22a462a0` | `17:29:23 → 17:29:42` | *（无文件）* | `17:31:19` | 无精确值（上界 ≤ 1m56s） | completed | [TC-06.md](./V4-Plan/TC-06.md) | *（仅对话文本输出）* |
| `r2-09` | V4-Ultra | TC-02 | `session-b269a3f6-ff3c-4048-8592-cbaff06aca46` | `17:29:26 → 17:29:43` | `17:31:28` | `17:32:50` | 1m54s – 3m24s（写完 ~1m45s–2m02s） | completed | [TC-02.md](./V4-Ultra/TC-02.md) | [规则文档_v0.1.md](./V4-Ultra/TC-02_artifacts/训练营学员跟进邮件Agent规则文档_v0.1.md) |
| `r2-10` | V4-Ultra | TC-04 | `session-f23c0595-a194-42c5-bc97-2605c94de17f` | `17:29:27 → 17:29:44` | `17:30:20` | `17:31:20` | 写完 ~36s – 53s（上界 ≤ 1m53s） | completed | [TC-04.md](./V4-Ultra/TC-04.md) | [filter_sales.py](./V4-Ultra/TC-04_artifacts/filter_sales.py) |
| `r2-11` | V4-Ultra | TC-05 | `session-ce300590-07d6-447f-a8de-b46c55831020` | `17:29:28 → 17:29:45` | `17:31:24` | `17:32:51` | 1m53s – 3m23s（写完 ~1m39s–1m56s） | completed | [TC-05.md](./V4-Ultra/TC-05.md) | [orders_to_excel.py](./V4-Ultra/TC-05_artifacts/orders_to_excel.py) |
| `r2-12` | V4-Ultra | TC-06 | `session-e0fb640c-33ea-4c85-9047-26c337747abd` | `17:29:30 → 17:29:46` | `17:31:13` | `17:36:39` | 3m21s – 7m09s（写完 ~1m27s–1m43s） | completed | [TC-06.md](./V4-Ultra/TC-06.md) | [售后Agent处理规则框架.md](./V4-Ultra/TC-06_artifacts/售后Agent处理规则框架.md), [after-sales-rules.config.yaml](./V4-Ultra/TC-06_artifacts/after-sales-rules.config.yaml) |
