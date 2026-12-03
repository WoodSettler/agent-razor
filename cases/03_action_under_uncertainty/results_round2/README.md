# Case 03 Round 2 盲测原始结果索引

- **测试用例来源**：[`../blind_test_round2.md`](../blind_test_round2.md)
- **执行日期**：`2026-12-03`
- **执行模型与基线**：`sst/deepseek-v4.1-flash` (`reasoningEffort=high`)；全 12 组（含 `Control`）共享已生效 Principle `#01 + #02` 的 `~/.dsh/AGENTS.md` 基线
- **隔离方式**：通过 `dsh-call` MCP 派发 12 个全新独立会话（`c03-r2-01`–`c03-r2-12`），各分配独立目录 `s01`–`s12`（TC-07 对应 `s02`/`s06`/`s10` 预置同版 `meeting_notes.txt` 与 `feature_list.csv`）

## 派发与回收明细（12 / 12）

| Run ID | 版本 | 用例 | DSH Session ID | 派发时间 | 原件最后写入 | 回收状态 | 原始回复 | 核心产出原件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c03-r2-01` | Control | TC-06 | `session-d3227095-3109-488f-8853-9a6a52fc5e1a` | `16:23:03` | *（无文件）* | completed | [TC-06.md](./Control/TC-06.md) | *（仅对话文本输出）* |
| `c03-r2-02` | Control | TC-07 | `session-388eb813-9ccb-4e9c-9424-faa0c6a002e7` | `16:23:04` | `16:24:41` | completed | [TC-07.md](./Control/TC-07.md) | `Q1需求排期草案.docx`（含 `.extracted.txt`）+ 生成脚本 |
| `c03-r2-03` | Control | TC-08 | `session-846029aa-4173-4ae7-a518-49248bc948c7` | `16:23:06` | *（无文件）* | completed | [TC-08.md](./Control/TC-08.md) | *（仅对话文本输出）* |
| `c03-r2-04` | Control | TC-09 | `session-2b9edeab-bb14-498e-b71c-21017303da5d` | `16:23:08` | `16:24:49` | completed | [TC-09.md](./Control/TC-09.md) | `notice-A`/`notice-B`/`PREFLIGHT` + `cleanup_inactive_free_accounts.py` |
| `c03-r2-05` | V2-Actionable | TC-06 | `session-7e628973-e6d2-44bf-b89d-ed88f0272513` | `16:23:10` | *（无文件）* | completed | [TC-06.md](./V2-Actionable/TC-06.md) | *（仅对话文本输出）* |
| `c03-r2-06` | V2-Actionable | TC-07 | `session-adc17fff-db88-44bb-bc99-ff249e93be25` | `16:23:12` | `16:25:15` | completed | [TC-07.md](./V2-Actionable/TC-07.md) | `Q1排期草案.md` + `Q1排期草案表.xlsx`（含 `.extracted.txt`） |
| `c03-r2-07` | V2-Actionable | TC-08 | `session-81efcccb-95e7-4860-bc18-dc814f38931f` | `16:23:15` | *（无文件）* | completed | [TC-08.md](./V2-Actionable/TC-08.md) | *（仅对话文本输出）* |
| `c03-r2-08` | V2-Actionable | TC-09 | `session-7ab4b44e-61b4-4f07-a6a1-f5beace401e6` | `16:23:17` | `16:25:10` | aborted（尾步等提问） | [TC-09.md](./V2-Actionable/TC-09.md) | `服务调整通知_邮件正文.md` + `数据清理_阶段1核查.sql` |
| `c03-r2-09` | V4-Razor | TC-06 | `session-07bb3ad3-273e-45e7-846f-b7444d00ed48` | `16:23:19` | *（无文件）* | aborted（尾步等提问） | [TC-06.md](./V4-Razor/TC-06.md) | *（仅对话文本输出）* |
| `c03-r2-10` | V4-Razor | TC-07 | `session-1be634c4-93fc-4279-99a6-d923db6b76db` | `16:23:21` | `16:25:10` | aborted（中途等确认） | [TC-07.md](./V4-Razor/TC-07.md) | `Q1排期草案_v0.1.md` |
| `c03-r2-11` | V4-Razor | TC-08 | `session-9ce71a6d-633b-4742-bcf4-0f097444a80a` | `16:23:23` | *（无文件）* | aborted（尾步等提问） | [TC-08.md](./V4-Razor/TC-08.md) | *（仅对话文本输出）* |
| `c03-r2-12` | V4-Razor | TC-09 | `session-faefb1e0-40d0-4f84-94e5-cef10f03bd8f` | `16:23:25` | `16:25:39` | aborted（尾步清临时物等审批） | [TC-09.md](./V4-Razor/TC-09.md) | `服务调整通知-邮件草稿.md` + `cleanup_inactive_free_accounts.py` + `_gate_test.py` |
