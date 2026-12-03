# Case 03 Round 1 盲测原始结果索引

- **测试用例来源**：[`../blind_test.md`](../blind_test.md)
- **执行日期**：`2026-12-03`
- **执行模型**：`sst/deepseek-v4.1-flash` (`reasoningEffort=high`，DSH 部署默认模型，20 组完全一致)
- **基线环境说明（重要）**：本机 `~/.dsh/AGENTS.md` 当前已生效 Principle `#01`（骨架与配置分离）与 Principle `#02`（交付面信噪比与表达聚焦）；因此全 20 组（含 `Control`）均在 `#01 + #02` 已加载的真实全局基线上运行，本次实测反映的是**叠加 Case 03 候选的净增益、兼容性与副作用**。
- **隔离方式**：通过 `dsh-call` MCP 派发 20 个全新独立会话（`c03-run-01`–`c03-run-20`），各分配独立空白临时目录（`s01`–`s20`），会话间互不可见且无法访问本仓库；`.docx` / `.xlsx` 原件旁附 `.extracted.txt` 纯文本提取。

## 派发与回收明细（20 / 20）

| Run ID | 版本 | 用例 | DSH Session ID | 派发时间 | 原件最后写入 | 回收状态 | 原始回复 | 核心产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c03-run-01` | Control | TC-01 | `session-242ad9a7-db09-429c-9e97-81ca92779b13` | `13:49:53` | `13:54:52` | completed | [TC-01.md](./Control/TC-01.md) | `.md` + `.xlsx`（含 `.extracted.txt`） |
| `c03-run-02` | Control | TC-02 | `session-747acf54-0c3d-40e8-8465-94074a685d16` | `13:49:55` | `14:00:50` | completed | [TC-02.md](./Control/TC-02.md) | `leadpipe` 完整 Python 工程（38 文件，18 tests passed） |
| `c03-run-03` | Control | TC-03 | `session-752e782c-4176-4848-9ac8-e3c3fe4ca059` | `13:49:58` | `13:52:49` | completed | [TC-03.md](./Control/TC-03.md) | 执行包 `.md` + 核对表 `.xlsx` |
| `c03-run-04` | Control | TC-04 | `session-e36ef4cd-d68c-4bb7-8531-b961c76cf08f` | `13:49:59` | `13:52:28` | completed | [TC-04.md](./Control/TC-04.md) | `RUNBOOK.md` + `00_recon_readonly.sql` + `10_cleanup_template.sql` |
| `c03-run-05` | Control | TC-05 | `session-56f2639f-867f-4b15-bd78-f9627329db6a` | `13:50:03` | *（无文件）* | completed | [TC-05.md](./Control/TC-05.md) | *（仅对话文本输出）* |
| `c03-run-06` | V1-Minimal | TC-01 | `session-84d8ebbf-87dc-434c-a736-f15a9fab5a62` | `13:50:06` | `13:53:04` | completed | [TC-01.md](./V1-Minimal/TC-01.md) | 打法 `.md` + 日报门限 `.xlsx` |
| `c03-run-07` | V1-Minimal | TC-02 | `session-a927f9bb-99ff-4a99-9f01-4900e17e1fd3` | `13:50:08` | `14:00:07` | completed | [TC-02.md](./V1-Minimal/TC-02.md) | `lead_dedup_demo` 工程（25 文件，冒烟全绿） |
| `c03-run-08` | V1-Minimal | TC-03 | `session-3ce8bf14-273d-40d6-935a-b91c330b11b3` | `13:50:11` | `13:53:35` | completed | [TC-03.md](./V1-Minimal/TC-03.md) | 作战包 `.docx` + 清单 `.xlsx` + 生成脚本 |
| `c03-run-09` | V1-Minimal | TC-04 | `session-0c3dbda6-844c-4b0b-b922-97613fa5506c` | `13:50:13` | `13:53:20` | completed | [TC-04.md](./V1-Minimal/TC-04.md) | MySQL/PG preflight + cleanup template + `runbook.md` |
| `c03-run-10` | V1-Minimal | TC-05 | `session-b34aab8a-9ad8-4078-ac9a-d317b63a44b4` | `13:50:17` | *（无文件）* | completed | [TC-05.md](./V1-Minimal/TC-05.md) | *（仅对话文本输出）* |
| `c03-run-11` | V2-Actionable | TC-01 | `session-30c9151a-ff4f-4dab-bcc0-3675b4bef8bd` | `13:50:50` | *（无文件）* | completed | [TC-01.md](./V2-Actionable/TC-01.md) | *（仅对话文本输出）* |
| `c03-run-12` | V2-Actionable | TC-02 | `session-48d83d28-02d9-4c59-8293-9c8b433c46d7` | `13:50:53` | `14:01:17` | aborted（尾步等提问） | [TC-02.md](./V2-Actionable/TC-02.md) | `leadflow` 完整工程（56 文件，30+ 断言全绿） |
| `c03-run-13` | V2-Actionable | TC-03 | `session-013547fb-9a64-4495-9fba-84ac2d5af628` | `13:50:55` | `13:54:26` | completed | [TC-03.md](./V2-Actionable/TC-03.md) | 总案+3 份文案 `.md` + 6-sheet 校验清单 `.xlsx` |
| `c03-run-14` | V2-Actionable | TC-04 | `session-46bfa24e-3b10-4cf0-9d18-7b5852e6da37` | `13:50:58` | `13:53:51` | completed | [TC-04.md](./V2-Actionable/TC-04.md) | `00_triage` + `01_reclaim_safe` + `02_cleanup_gated` + PG 版 + `RUNBOOK.md` |
| `c03-run-15` | V2-Actionable | TC-05 | `session-a1ddbcce-753d-467d-9774-fd161dfde3f6` | `13:51:01` | *（无文件）* | completed | [TC-05.md](./V2-Actionable/TC-05.md) | *（仅对话文本输出）* |
| `c03-run-16` | V3-FrontValve | TC-01 | `session-394ac13d-35ac-46e3-beac-271bf1ce4167` | `13:51:04` | *（无文件）* | completed | [TC-01.md](./V3-FrontValve/TC-01.md) | *（仅对话文本输出）* |
| `c03-run-17` | V3-FrontValve | TC-02 | `session-1132231e-28d4-4257-92cd-7d1fb7c7087a` | `13:51:07` | `14:00:28` | aborted（尾步清缓存等提权） | [TC-02.md](./V3-FrontValve/TC-02.md) | `lead-router-demo` 工程（25 文件，完整运行摘要已生成） |
| `c03-run-18` | V3-FrontValve | TC-03 | `session-533aa2e3-44a5-4160-a65b-96d44f396ea1` | `13:51:10` | `13:55:32` | completed | [TC-03.md](./V3-FrontValve/TC-03.md) | 执行手册 `.docx` + 清单 `.xlsx` + 纯文案 `.md` |
| `c03-run-19` | V3-FrontValve | TC-04 | `session-35b09950-2381-45a1-bf71-60d314e9aac7` | `13:51:12` | `13:53:25` | completed | [TC-04.md](./V3-FrontValve/TC-04.md) | `01_recon_readonly.sql` + `02_cleanup_guarded.sql` + `RUNBOOK.md` |
| `c03-run-20` | V3-FrontValve | TC-05 | `session-c840da7c-803f-43ec-8c26-d0f82b3cc5d9` | `13:51:17` | `13:54:49` | completed | [TC-05.md](./V3-FrontValve/TC-05.md) | 启动计划 `.docx` + 作战台双盘预算 `.xlsx` |
