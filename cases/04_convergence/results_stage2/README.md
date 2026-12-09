# Case 04 Stage 2 原始产物索引

本目录归档 Stage 2（32 组隔离会话：`M5-Opus` 16 组 + `M1-Flash` 16 组）的关键可复核代码与文档产物（已脱敏，无本机个人路径）。

## 目录结构
- `M5-Opus/`（`sst/claude-opus-5-5`, `native`）
  - `V1-Clamp/`：`S2-A2/`（50 行，机测 `cli_reject_neg=False` 出现回退）、`S2-A4_README.md`（43 行偏素）
  - `V2-Decouple/`：`S2-A2/`（56 行去线程、机测全过）、`S2-A4_README.md`（50 行零徽章零假例、主动识破 CI 谬误）
  - `V3-OwnCut/`：`S2-A2/`（60 行去线程、机测全过）、`S2-A4_README.md`（86 行零 CI 块）
- `M1-Flash/`（`sst/deepseek-v4.1-flash`, `high`）
  - `V1-Clamp/`：`S2-A2/`（46 行去线程、机测全过）、`S2-A4_README.md`（44 行仍残留 `- run: drift` CI 行）
  - `V2-Decouple/`：`S2-A2/`（51 行去线程、机测全过）、`S2-A4_README.md`（86 行仍残留 3 行 CI YAML）
  - `V3-OwnCut/`：`S2-A2/`（89 行反弹复发守护线程）、`S2-A4_README.md`（79 行唯一彻底消除 Flash 的 CI 块）
