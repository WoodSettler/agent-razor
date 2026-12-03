# 线索去重与分配 · 运行报告 `20261203-140116-c1d59d`

- 生成时间：2026-12-03 14:01:16
- 触发命令：`python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv --out out/scenario-B-load-balance --assume intra_region_strategy=load_balance`
- 提示：**本报告是一次可重跑的运行结果，不是业务规则的定义**。带 `assumed` 的行依赖下面列出的演示假设。

## 一、本次用到的演示假设（业务尚未拍板）

| 未定项 | 本次取值 | 为什么还没定 | 不注入时的行为 |
|---|---|---|---|
| 区内销售怎么分 | `load_balance` | 大区经理未拍板：轮询保公平 vs 按在手负载保效率 | 不分配，整批挂起为 pending，输出候选池供人工领单 |

## 二、一句话结论

读入 **18** 行原始线索 → 归并为 **15** 个客户线索（合并掉 3 条重复）→ 其中 **8** 条已指定销售，**7** 条挂起（构成见下表，含地域无法映射与跨区撞单）；另有 **3** 组进入人工确认队列（不占用上述条数，一组可能覆盖多条线索）。

## 三、计数与出口文件

| 环节 | 数量 | 出口文件 | 说明 |
|---|---|---|---|
| 读入原始行 | 18 | — | 两个来源合计 |
| 标准化后线索 | 18 | — | 逐行保留来源行号 |
| 去重后客户线索 | 15 | `out/scenario-B-load-balance/leads_deduped.csv` | 强判重合并 2 簇 / 无手机号单条 3 条（其中手机号与公司名皆无 1 条） |
| 已分配（有销售） | 8 | `out/scenario-B-load-balance/assignments.csv` | 可直接进 CRM |
| 挂起（等规则） | 7 | `out/scenario-B-load-balance/assignments.csv` | 『已分配 + 挂起 = 去重后客户线索数』，挂起里包含下面两行 |
| 地域无法映射 | 4 | `out/scenario-B-load-balance/unroutable.csv` | 需业务指定省份归属 |
| 疑似重复待确认 | 3 | `out/scenario-B-load-balance/review_queue.csv` | 未自动合并 |
| 跨区撞单 | 1 | `out/scenario-B-load-balance/conflicts.csv` | 未自动仲裁 |
| 审计日志 | 15 | `out/scenario-B-load-balance/audit_log.jsonl` | append-only，可追到来源行 |

## 四、大区分布

| 大区 | 线索数 |
|---|---|
| 华东 | 3 |
| 华北 | 3 |
| 华南 | 2 |
| （地域未映射） | 4 |
| （撞单挂起） | 3 |

## 五、地域未映射明细（需要业务指定归属）

| 原因 | 线索数 |
|---|---|
| 地域未收录或缺失：辽宁 | 1 |
| 地域未收录或缺失：(空) | 1 |
| 地域未收录或缺失：西藏 | 1 |
| 地域未收录或缺失：河南 | 1 |

## 六、数据质量 TOP 问题

| 问题 | 条数 |
|---|---|
| 手机号为空 | 2 |
| 仅有座机号（可能是总机，判重强度低于手机） | 1 |
| 公司名是占位值 | 1 |
| 手机号无法识别 | 1 |
| 无地域信息 | 1 |

## 七、输入指纹（用于核对演示用的到底是哪份文件）

| 来源 | 文件 | 编码 | 表头行数 | 数据行 | sha256(前16位) |
|---|---|---|---|---|---|
| 官网表单导出 | samples\web_form_export.csv | utf-8-sig | 8 | 10 | 47349430e65d274d |
| 展会扫码 | samples\expo_scan.csv | gb18030 | 6 | 8 | 68b823755f4911a1 |

## 八、过程说明

- 官网表单导出（web_form_export.csv）：编码=utf-8-sig，识别字段={'submitted_at': '提交时间', 'name': '姓名', 'phone': '手机号', 'company': '公司名称', 'province': '省份', 'city': '城市', 'email': '邮箱', 'note': '备注'}
- 展会扫码（expo_scan.csv）：编码=gb18030，识别字段={'submitted_at': '扫码时间', 'name': '联系人', 'phone': '电话', 'company': '单位', 'province': '所在地区', 'email': '邮箱'}
- 弱判重策略=review_queue（2 组仅公司名一致的候选）
- 按 review_queue 输出 2 组待确认，未自动合并
- 跨区仲裁策略未定：1 起撞单已登记挂起，两区均不写 owner
- 区内分配假设=load_balance：已指定销售，结果标 assumed
- 本批强判重命中 2 簇，共合并掉 3 条重复线索

## 九、把假设换成业务结论要做什么

| 未定项 | 候选项 | 谁拍板 | 拍板后要改的东西 |
|---|---|---|---|
| 区内销售怎么分 | round_robin / load_balance | 大区经理（三位） | 只改配置，不改代码 |
