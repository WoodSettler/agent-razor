# 每日数据分发 Agent

每天定时从上游取业务数据 → 初筛 → 转换成标准格式 → 发到指定邮箱；任何一步失败都有确定的处置方式。

- **设计说明（先读这个）**：[`DESIGN.md`](DESIGN.md) —— 七阶段流程、四类错误、逐阶段异常矩阵。
- **参考实现**：[`daily_dispatch.py`](daily_dispatch.py) —— 仅用 Python 标准库（3.11+）。
- **配置模板**：[`config.example.toml`](config.example.toml) —— 所有「某处」的槽位。

## 快速开始

```bash
cd daily-data-agent

# 1) 造一份可运行的配置（默认 fetch/deliver 都走本地文件，不联网）
cp config.example.toml config.toml

# 2) 跑一遍完整链路（邮件写在 runs/<run>/outbox/*.eml）
python daily_dispatch.py -c config.toml --biz-date 2026-11-27

# 3) 演练模式：不发信
python daily_dispatch.py -c config.toml --dry-run

# 4) 验证：单元测试 + 端到端异常场景
python -m unittest discover -s tests -v
python verify.py
```

## 常用参数

| 参数 | 用途 |
|---|---|
| `--biz-date 2026-11-27` | 指定**业务日期**（默认按 `biz_date_offset_days` 推算） |
| `--from-stage deliver` | 从指定阶段断点续跑（fetch/validate/filter/transform/render/deliver/finalize） |
| `--dry-run` | 只渲染并落盘，不真发，也不写幂等账本 |
| `--force-continue` | 人工确认数据无误后，放行被 HOLD 冻结的业务日期 |
| `--force-resend` | 忽略幂等账本强制重发 |
| `--simulate fetch:transient:9` | 失败注入，用于演练异常处理路径 |
| `--verbose` | 打印 DEBUG 日志（含每条筛选规则命中数） |

## 退出码（调度器只需看这个）

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 10 | 数据质量异常，已冻结待人工确认 |
| 20 | 永久失败（认证/404/收件人被拒） |
| 21 | 配置/模板/规则错误 |
| 30 | 瞬时故障重试耗尽 |
| 40 | 连告警都发不出去，需外部监控接管 |

## 目录结构

```
daily-data-agent/
├── DESIGN.md              设计文档（流程 + 异常处理矩阵）
├── daily_dispatch.py      参考实现
├── config.example.toml    配置模板（所有可替换槽位）
├── config.toml            本地运行配置（由模板复制而来）
├── fixtures/              示例上游数据
├── tests/test_pipeline.py 单元测试
├── verify.py              端到端异常场景验证器
├── runs/<run_id>/         每次运行的产物：raw/filtered/standard/message/manifest/run.jsonl
└── state/                 幂等账本、历史行数、HOLD 冻结标记
```
