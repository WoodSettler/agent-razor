# leadflow · 销售线索自动去重与分配（Demo 骨架）

给周五演示用的最小可用骨架：读两条渠道的 CSV → 判重 → 分大区 → 区内分配 → 落盘 + 审计日志。
**没有正式 CRM 写入**（接口 12-09 才开权限），用 CSV 落盘替代，写入端接口已按协议留槽。

- 推进方案：[PLAN.md](PLAN.md)
- 未定项与拍板责任：[DECISIONS.md](DECISIONS.md)

## 快速开始

```powershell
# 0) 生成演示样例数据（样例仅用于验证链路，不含真实客户）
python tools/make_samples.py

# 1) 先确认真实文件的编码与表头（拿到新文件第一件事就做这个）
python -m leadflow inspect samples/web_form_export.csv --source web_form

# 2) 跑主链路：不注入任何假设，未定项全部挂起
python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv --out out

# 3) 演示"如果选了不同策略会怎样"
python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv `
    --out out/scenario-A-round-robin --assume intra_region_strategy=round_robin
python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv `
    --out out/scenario-B-load-balance --assume intra_region_strategy=load_balance
python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv `
    --out out/scenario-C-first-touch `
    --assume intra_region_strategy=round_robin --assume cross_region_policy=first_touch

# 4) 存量历史数据只读体检（不写回）
python -m leadflow history-scan --path samples/history_sample.csv --out out

# 其他
python -m leadflow selftest   # 30+ 条行为断言
python -m leadflow slots      # 打印未定项登记表（开会投屏用）
python run_demo.ps1           # 1~4 一次跑完
```

## 产物

| 文件 | 内容 | 给谁看 |
|---|---|---|
| `out/run_report.md` | 演示主画面：假设清单、计数、大区分布、数据质量、输入指纹 | 业务负责人 |
| `out/assignments.csv` | 每条线索分到哪个大区、哪个销售、`判断依据`列（decided/assumed/pending/no_basis） | 销售运营 |
| `out/leads_deduped.csv` | 去重后的客户线索，含"来源行"可回溯 | 抽查用 |
| `out/review_queue.csv` | 疑似重复 + 无法判重，待人工确认 | 销售运营 |
| `out/conflicts.csv` | 跨区撞单登记，含证据与候选大区 | 销售负责人 |
| `out/unroutable.csv` | 地域无法映射的线索，需业务指定省份归属 | 销售负责人 |
| `out/audit_log.jsonl` | append-only，每条结论可追到来源文件与行号 | 事后追查 |
| `out/history_scan_report.md` | 存量脏数据规模与三种清洗力度的可逆性对比 | 销售运营 + 数据 |

## 目录结构

```
PLAN.md / DECISIONS.md        推进方案与未定项清单
config/
  leadflow.toml               已定值 + 未定项空槽（改配置不改代码）
  region_map.candidate.csv    省份→大区（候选表，含争议标注）
  city_province.candidate.csv 城市→省份（候选表）
leadflow/
  models.py      数据结构与"判断依据"标签
  normalize.py   手机号/公司名/地域/时间归一化
  ingest.py      CSV 读取：编码嗅探、表头映射
  dedupe.py      强判重合并 / 弱判重送人工 / 无依据标记
  assign.py      分派大区 + 区内分配 + 跨区撞单登记
  sinks.py       输出端（CSV / 审计日志 / CRM 桩）
  report.py      运行报告
  history.py     存量只读体检
  pipeline.py    主流程编排
  cli.py         命令行
tools/make_samples.py          生成样例数据
samples/                       两个来源的样例（一个 utf-8-sig、一个 gb18030）
```

## 三个刻意做的设计取舍

1. **未定项不补默认值，只走挂起。** 配置留空时，代码不会"先这样吧"，而是把这条线索挂起并写明卡在哪一步。销售业绩归属写错的代价，远大于"这批暂时没人领"。
2. **假设必须显式注入，并且带标签。** 演示时可以 `--assume` 临时选一个策略，但报告抬头会列出所有假设，每条受影响的记录标 `assumed`，不会被误读成业务结论。
3. **判重强度分级。** 手机号一致 = 自动合并；只公司名一致 = 只提候选、不合并。后者在样例里 18 行就出现 2 组（"华为""中建"），自动合并等于把不同客户的线索吞掉，不可逆。

## 本轮未做（明确不做，避免误期）

- CRM 真实写入、重试、并发控制（等 12-09 接口权限）
- 存量数据写回（`apply`），当前只有只读体检
- 大数据量性能优化（Demo 规模几十至几万条，够用）
- 增量的持久化去重索引（当前每次全量跑；接 CRM 前需要补，否则跨批次判重不完整）
