# 线索去重与分配 —— 运行对账报告

- 运行时间：2026-12-03T14:00:07+08:00
- 模式：`demo`　出站通道：`local_outbox`
- 规则版本：`v0.1`
- 输入文件：2 个，原始行 19 条
- 数据库：`out/demo.sqlite`

## 1. 一句话结论

本次 19 条原始行归并为 **13** 条线索，其中 **5** 条已按地域落到大区与销售，**8** 条因未拍板口径挂起，**7** 项待人工处理。出站报文 10 条已写入本地 outbox，等 CRM 开通后回放。

## 2. 未决插槽台账（本次运行实际采用的口径）

| 插槽 | 本次取值 | 来源 | 决策人 | 待定问题 |
|---|---|---|---|---|
| dedupe.company_name_only_policy | review_queue | 本次运行显式覆盖（演示临时决策，待正式拍板） | 业务（线索运营） | 线索里手机号为空、只留公司简称时如何判重？ |
| assignment.intra_region_strategy | round_robin | 本次运行显式覆盖（演示临时决策，待正式拍板） | 三大区经理 | 区内销售按轮询分配，还是按当前在手线索负载分配？ |
| conflict.cross_region_arbitration | flag_only | 本次运行显式覆盖（演示临时决策，待正式拍板） | 销售运营 + 大区经理 | 同一集团客户被两个大区跟进时如何仲裁？ |
| backfill.legacy_cleanup | **未定** | 配置已确认 | 数据 + 销售运营 | 存量 3 万条历史脏数据是否清洗？ |

## 3. 本次结果依赖的草稿值

- 省级行政区 -> 大区映射为草稿，路由结果需业务确认
- 华东 销售名单为占位，非真实花名册
- 华南 销售名单为占位，非真实花名册
- 华北 销售名单为占位，非真实花名册

> 以上为草稿，业务确认后需重跑；重跑是确定性的，不需要人工比对。

## 4. 采集与清洗

| 质量分级 | 条数 |
|---|---|
| ok | 12 |
| needs_review | 6 |
| rejected | 1 |

| 清洗问题 | 条数 |
|---|---|
| phone_missing | 7 |
| phone_invalid | 1 |
| phone_not_mobile | 1 |
| company_missing | 1 |
| region_missing | 1 |

## 5. 判重

| 组内原始行数 | 组数 |
|---|---|
| 1 | 9 |
| 2 | 2 |
| 3 | 2 |

| 规则 | 动作 | 命中次数 |
|---|---|---|
| R1 | auto_merge | 3 |
| R2 | auto_merge | 2 |
| R5 | keep_separate | 2 |
| R3 | review | 2 |
| R4 | review | 1 |

### 部分决策留痕（为什么合并 / 为什么没合并）

| 规则 | 动作 | 置信度 | 命中键值 | 涉及原始行 | 理由 |
|---|---|---|---|---|---|
| R1 | auto_merge | 0.99 | +8613800138000 | expo_scan_20261128.csv#2, website_form_20261202.csv#2, website_form_20261202.csv#3 | 手机号相同（phone_e164=+8613800138000），同一联系人可确认为重复线索 |
| R1 | auto_merge | 0.99 | +8613712345678 | expo_scan_20261128.csv#7, website_form_20261202.csv#10, website_form_20261202.csv#11 | 手机号相同（phone_e164=+8613712345678），同一联系人可确认为重复线索 |
| R1 | auto_merge | 0.99 | +8615912345678 | expo_scan_20261128.csv#5, expo_scan_20261128.csv#6 | 手机号相同（phone_e164=+8615912345678），同一联系人可确认为重复线索 |
| R2 | auto_merge | 0.95 | zhangwei@huichuang.com | website_form_20261202.csv#2, website_form_20261202.csv#3 | 邮箱相同（email=zhangwei@huichuang.com），同一联系人可确认为重复线索 |
| R2 | auto_merge | 0.95 | lina@hongtu-group.com | expo_scan_20261128.csv#3, website_form_20261202.csv#4 | 邮箱相同（email=lina@hongtu-group.com），同一联系人可确认为重复线索 |
| R3 | review | 0.60 | 宏图|王强 | expo_scan_20261128.csv#4, website_form_20261202.csv#5 | 公司名与联系人姓名均相同（宏图 / 王强），但手机号不同或缺失；同一公司同姓名的两个人无法自动区分，转人工复核 |
| R3 | review | 0.60 | 杭州精密仪器|赵敏 | website_form_20261202.csv#6, website_form_20261202.csv#7 | 公司名与联系人姓名均相同（杭州精密仪器 / 赵敏），但手机号不同或缺失；同一公司同姓名的两个人无法自动区分，转人工复核 |
| R4 | review | 0.40 | 中科智造 | expo_scan_20261128.csv#8, website_form_20261202.csv#13 | 公司名相同（中科智造）且双方手机号、邮箱均缺失；剥离地域前缀后为「中科智造」；仅有公司名这一个弱信号，无法判定是「同一联系人重复提交」还是「同一家公司的两个不同联系人」，转人工复核队列，等待业务口径 |
| R5 | keep_separate | 1.00 | 宏图 | expo_scan_20261128.csv#4, website_form_20261202.csv#5 | 同一公司（宏图）的线索分别落在 华北、华南 多个大区，判定为跨区撞单；不做自动合并，挂冲突队列等待仲裁口径 |
| R5 | keep_separate | 1.00 | 广州粤海贸易 | expo_scan_20261128.csv#7, website_form_20261202.csv#10, website_form_20261202.csv#11 | 同一公司（广州粤海贸易）的线索分别落在 华东、华南 多个大区，判定为跨区撞单；不做自动合并，挂冲突队列等待仲裁口径 |

## 6. 分配

| 状态 | 条数 |
|---|---|
| pending_review | 6 |
| assigned | 5 |
| unassigned | 1 |
| pending_arbitration | 1 |

| 大区 | 归属销售 | 已分配条数 |
|---|---|---|
| 华东 | 华东-销售A | 2 |
| 华北 | 华北-销售A | 2 |
| 华南 | 华南-销售A | 1 |

负载快照（load_balanced 策略下用于挑最少者）：

| 大区/销售 | 在手条数 |
|---|---|
| 华东/华东-销售A | 2 |
| 华北/华北-销售A | 2 |
| 华南/华南-销售A | 1 |

## 7. 待人工处理

| 类型 | 级别 | 条数 |
|---|---|---|
| invalid_contact | warn | 2 |
| same_account_multi_region | warn | 2 |
| company_name_only | warn | 1 |
| cross_region_group | block | 1 |
| missing_region | block | 1 |

## 8. 出站报文

共 10 条写入 `crm_outbox`（target=`local_outbox`），状态均为 `pending`；已导出前 10 条到 `crm_payload_preview.jsonl`。

> 未定项的线索**不会**进入出站队列。宁可挂起也不推不确定性到 CRM，因为 CRM 侧的写入会触发销售跟进动作，回退成本远高于重跑。
