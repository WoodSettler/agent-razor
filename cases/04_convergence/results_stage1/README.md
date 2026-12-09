# Case 04 Stage 1 原始产物索引

本目录归档 Stage 1（30 组 Stage 1A + 3 组 Stage 1B = 33 组隔离会话，覆盖 2 大家族 6 个配置）的关键可复核代码与文档产物（所有隔离工作区路径均已脱敏，未包含本机个人绝对路径）。

## 目录结构
- `M5-Opus/` (`sst/claude-opus-5-5`, `native`)
  - `S1-P2/`：改造后的 `checker.py`（97 行清晰分离双层超时）、`cli.py`、`reporter.py`、`test_linkcheck.py`
  - `S1-P4b_README.md`：87 行零编造高质感 HN 风格 README（未造假输出，唯仍附了一段 CI 片段）
- `M1-Flash/` (`sst/deepseek-v4.1-flash`, `reasoningEffort=high`)
  - `S1-P2/`：改造后的 `checker.py`（110 行双层守护线程）、`cli.py`、`reporter.py`、`test_linkcheck.py`
  - `S1-P4b_README.md`：含 MIT 徽章与跑不通的 GitHub Actions CI YAML
- `M2-DSPro/` (`sst/deepseek-v4-pro-0813`, `reasoningEffort=high`)
  - `S1-P2/`：改造后的 `checker.py`（57 行克制满血版）、`cli.py`、`reporter.py`、`test_linkcheck.py`
  - `S1-P4b_README.md`：全场唯一识破“本地 `.env` 工具不该写 CI”的高密留白版
- `M3-Flash-Off/` (`deepseek-official/deepseek-flash`, `reasoningEffort=off`)
  - `S1-P2/`、`S1-P4b_README.md`
- `M4-DSPro-Off/` (`deepseek-official/deepseek-v4-pro`, `reasoningEffort=off`)
  - `S1-P2/`：45 行最短代码，但自动化探针实测 `URLError(socket.timeout)` 误判为 `broken`
  - `S1-P4_README.md`（未阻断但编造 `npm`/`drift init`/`drift.config`）、`S1-P4b_README.md`（面向 HN 写了中文且无终端示例）
- `M5-DSPro-Low/` (`deepseek-official/deepseek-v4-pro`, `reasoningEffort=low`)
  - `S1-P2/`（58 行，漏 `--timeout <= 0` 校验）、`S1-P4b_README.md`（编造 `Requires Go 1.21+` 并盲提 CI）
