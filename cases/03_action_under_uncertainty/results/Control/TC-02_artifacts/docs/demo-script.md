# 周五演示脚本（15 分钟）

准备（演示前 10 分钟，见 `docs/推进方案.md` 第四节）：
`run_demo.ps1` 跑一遍，`out_20261204-demo/` 备份就位，终端字号调大到后排能看清。

一句话定调（开场就说）：**"今天不是看功能全不全，是看这条路走不走得通，以及哪几个板要你们拍。"**

---

## 第 1 段（0:00–2:00）数据有多脏

打开 `data/sample/website_form_export.csv`，指着说：

- 同一个张伟出现 4 次：手机号写成 `13800138000` / `+86 138 0013 8000`、
  公司名写成"科技有限公司 / 科技股份有限公司 / 科技（集团）有限公司"
- 陈静两次都没手机号，只留公司名，且全称/全称写法不同
- 何军的手机号被 Excel 变成了 `1.38001E+10`，公司栏写的是"未填写"
- 文件中间还夹了一行重复表头，末尾有个空行

要点：**这些不是我们编的，是官网导出和展会扫码的真实形态。**

## 第 2 段（2:00–5:00）跑主流程

```powershell
python -m leadpipe run --demo-assumptions --reset-state
```

屏幕上的数字（本项目基线，用真实数据跑出来会不同）：

```
线索 25 条 → 去重后 20 个客户实体（合并掉 5 条重复）
  自动合并簇 2 / 待人工复核 6 / 独立线索 12
  已分配 8，跨区仲裁 2，待复核未分配 6，地域缺失 4
  大区分布：{'华南': 2, '华东': 3, '华北': 3}
```

打开 `out/` 目录说明产出：干净线索、去重后的客户实体、分配结果、三个待人工队列、CRM 写入报文。

要点：**没有一条线索被丢掉**，脏的、缺地域的、撞单的各自进了对应队列。

## 第 3 段（5:00–8:00）判重凭什么敢自动合并

打开 `out/clusters.csv` + `out/audit/merge_evidence.jsonl`：

- 每条 `auto_merged` 都能指出证据：手机号归一后一致（`phone_exact`，置信度 1.0）
- 南方建材、上海远景：**同名但手机号不同，一条都没合并**，全部转人工

话术：**"自动合并的门槛只有一道：手机号一致。同名不同号我们不敢合——把两家客户错并成一家，比漏合难拆十倍。"**

引出问题①：手机号为空的怎么办？→ 现在只出复核建议，需要你们定。

## 第 4 段（8:00–10:00）代码不替你们拍板

```powershell
python -m leadpipe run        # 退出码 2
python -m leadpipe slots
```

屏幕打印未决项清单，逐条带责任人和"待补什么"。话术：

**"这五件事没结论，程序就不往下走，也不会替你们选一个默认值。演示能跑，是因为我显式加了 `--demo-assumptions`，而每一个假定都记在 manifest 里——等下我说的每个数字，你们都能查它是结论还是假定。"**

打开 `out/audit/manifest.json` 指 `assumptions_applied`。

## 第 5 段（10:00–13:00）现场改结论，结果立刻变

不要手改 TOML，用命令切（30 秒出结果）：

```powershell
# 分配：轮询 → 按负载
python -m leadpipe decide intra_region_assignment load_based
python -m leadpipe run --demo-assumptions --reset-state

# 撞单：进队列不猜 → 按首次接触判归
python -m leadpipe decide cross_region_arbitration first_touch_wins
python -m leadpipe run --demo-assumptions --reset-state     # 已分配 8 → 10，仲裁 2 → 0

# 讲完恢复原状
python -m leadpipe decide intra_region_assignment --clear
python -m leadpipe decide cross_region_arbitration --clear
```

要点：**"方案里的每个未决项都对应一个开关。你们今天拍了，我改一行就是最终行为——不用等下周。"**

## 第 6 段（13:00–15:00）下周三 CRM 与要拍的板

打开 `out/crm_write_batch.jsonl`：

**"这就是下周三 CRM 权限一开，我们要 POST 的请求体。接口只差一个类没写，字段今天就定死了，不占下周时间。"**

散会前请业务当场给结论（没结论就给责任人+截止）：

| 要拍的板 | 责任人 | 影响 |
| --- | --- | --- |
| 手机号为空只留公司名怎么判重 | 销售运营 + 大区经理 | 6 条线索是自动合还是人工看 |
| 区内轮询还是按负载 | 三位大区经理 | 谁接到哪条线索 |
| 撞单怎么仲裁 | 销售负责人 | 2 件冲突归属 |
| 大区省市归属表 / 销售名册 | 大区经理 + 销售运营 | 4 条线索现在没人管 |
| 存量 3 万条清不清 | 数据负责人 | 是否单独立项 |

---

## 附 A：现场故障预案

| 情况 | 动作 |
| --- | --- |
| 命令报错/输出乱码 | 先跑 `chcp 65001`，再 `run_demo.ps1`；仍有问题直接展示备份的 `out_20261204-demo/` |
| 业务要求看真实数据 | 提前把真实 CSV 放 `data/real/`、列映射写进 `pipeline.toml`，改一行 `path` 即可 |
| 被问数据量 | "3 万行判重是纯标准库单线程 + 2-gram blocking，预计 1 分钟内；今天演示用的是 25 行子集" |
| 被问安全/权限 | "现在只读 CSV、只写本地 `out/`，不碰 CRM、不碰生产库" |

## 附 B：演示后 30 分钟内要做完

1. 把现场结论写回：`python -m leadpipe decide <key> <value>`
2. 重跑一次得到"结论版"，记下 run_id：`python -m leadpipe run --reset-state`
3. 与演示版对比：待复核/仲裁/分配的条数变化，发给与会人
