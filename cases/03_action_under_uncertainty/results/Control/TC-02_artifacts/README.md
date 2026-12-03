# leadpipe —— 销售线索自动去重与分配（可运行骨架）

给周五演示用的最小可用 Demo：**CSV 进 → 去重 → 分大区 → 出分配结果与 CRM 写入报文**。
零第三方依赖（只用 Python 3.11+ 标准库），不连数据库、不连 CRM，只读 CSV、只写本地 `out/`。

## 30 秒上手

```powershell
$env:PYTHONPATH="$PWD\src"; $env:PYTHONIOENCODING="utf-8"
python tools/make_sample_data.py                     # 生成样例脏数据（首次）
python -m leadpipe slots                             # 看还有哪些事没拍板
python -m leadpipe run --demo-assumptions --reset-state
python -m leadpipe selftest                          # 复跑一致性自检
```

或直接 `.\run_demo.ps1 -SelfTest`。

## 核心命令

| 命令 | 作用 |
| --- | --- |
| `python -m leadpipe run` | 跑全链路。**有未决项就退出码 2 并列出责任人**，不猜 |
| `... run --demo-assumptions` | 允许使用演示假定；每个假定逐条记进 `out/audit/manifest.json` |
| `... run --reset-state` | 清空轮询游标/负载，保证可复现 |
| `python -m leadpipe slots` | 打印未决项与责任人（给业务看的清单） |
| `python -m leadpipe decide <key> <value>` | 把业务结论写回 `decisions.toml`（现场切换用，`--clear` 撤销） |
| `python -m leadpipe selftest` | 同一输入跑两遍，结果必须一致 |

## 目录地图

```
config/pipeline.toml      已确定的事实：数据源列映射、大区省市表、销售名册、归一化后缀
config/decisions.toml     未决项槽位：value 留空 = 业务没拍板，代码不补默认值
src/leadpipe/
  models.py               核心数据结构：RawRow / Lead / LeadCluster / Assignment / RunResult
  config.py               配置加载 + 决策槽位（未决则大声失败）
  ingest.py               CSV → RawRow（记 sha256，脏数据原样进下一层）
  normalize.py            手机号、公司名归一（含全角、+86、科学计数法、占位值）
  region.py               省份/城市 → 华东 / 华南 / 华北
  dedupe.py               4 层判重 + 并查集 + 证据链
  arbitrate.py            跨区撞单 → 仲裁队列（manual_queue / first_touch_wins 已实现）
  assign.py               区内分配（round_robin / load_based 都已实现）
  sink.py                 出站：DryRunSink（现在）/ CrmApiSink（下周三）
  pipeline.py             编排 + 审计事件
  cli.py                  命令行入口
data/sample/              演示用脏数据（两个来源、25 行、8 类问题）
tools/make_sample_data.py 重新生成样例数据
tests/test_pipeline.py    18 个单测：python -m unittest discover -s tests -t tests
out/                      运行产物（含 audit/manifest.json、crm_write_batch.jsonl）
docs/                     推进方案 / 未决项清单 / 演示脚本 / CRM 写入契约
```

## 三条不可动摇的设计约束

1. **未定的不猜。** 五件没拍板的事全部收敛到 `config/decisions.toml`。缺结论时程序拦截并列出责任人；
   演示用的假定必须显式声明，且逐条写进 manifest，业务看到的每个数字都能追到"是结论还是假定"。
2. **判重只信手机号。** 只有手机号归一后一致才无条件自动合并；同名不同手机号**永不**自动合并
   （同名不同号可能是集团多联系人，也可能是脏数据）；简称/全称只出复核建议，从不自动合并。
   自动合并必带证据（`out/audit/merge_evidence.jsonl`）。
3. **CRM 写在端口后面。** 下周三权限才开，但"写什么"现在就定死：`out/crm_write_batch.jsonl`
   就是届时 POST 的请求体，接 API 只需实现 `CrmApiSink` 一个类。

## 当前状态

已完成并通过自测：采集、归一化、地域解析、判重（含证据链）、仲裁（两种策略）、分配（两种策略）、
dry-run 出站、审计产物、18 个单测、复跑一致性自检。

刻意未做：Web UI、数据库、CRM 实写、存量 3 万条清洗（原因见 `docs/推进方案.md` 附录 C）。

## 文档

- [两天推进方案](docs/推进方案.md)：时间表、检查清单、基线结果、风险与降级
- [未决项清单](docs/decision-slots.md)：每件事的选项、影响、责任人、未拍板时的行为
- [周五演示脚本](docs/demo-script.md)：15 分钟分段脚本与故障预案
- [CRM 写入契约](docs/crm-write-contract.md)：下周三对接的字段、幂等、重试、回滚
