# CRM 写入契约（下周三 12/9 对接用）

状态：**未开通权限，未联调**。本文件定义我方向 CRM 发什么，字段名以 CRM 侧确认为准。
Demo 阶段等价产物：`out/crm_write_batch.jsonl`（每行一个请求体，即下面 schema）。

## 1. 调用方式

| 项 | 约定 | 待 CRM 侧确认 |
| --- | --- | --- |
| 端点 | `POST {CRM_BASE}/api/v1/leads:upsert` | 真实路径 |
| 认证 | 服务账号 Token（不入库、不写进仓库） | 认证方式与有效期 |
| 批量 | 每次 ≤ 200 条；当前 demo 量级远小于此 | 上限是否可调 |
| 幂等键 | `external_id`（= 去重簇 ID，由线索内容哈希而来，稳定） | CRM 是否按此键去重 |
| 重试 | 网络错误/5xx 重试 3 次，指数退避；4xx 不重试并落 `out/audit/failed.jsonl` | 限流阈值 |
| 超时 | 单次 10s | — |
| 回滚 | `external_id` 列表 + 写入批次号，支持按批次撤销 | 是否提供撤销接口 |

## 2. 请求体字段

```json
{
  "external_id": "C-1e7b5ba4080d",
  "phone": "13900139000",
  "company_name": "深圳市海川电子有限公司",
  "contact_name": "李娜",
  "email": "lina@haichuan.cn",
  "province": "广东",
  "city": "深圳",
  "campaign": "官网-首页",
  "region": "华南",
  "owner": "华南-01",
  "source": ["expo_scan", "website_form"],
  "source_lead_ids": ["L-1cb9885659", "L-d4795c810e"],
  "merged_count": 2,
  "dedupe": {
    "matched_by": ["phone_exact"],
    "confidence": 1.0,
    "evidence_count": 1
  },
  "created_at": "2026-11-22 10:00:00"
}
```

| 字段 | 来源 | 说明 |
| --- | --- | --- |
| `external_id` | `LeadCluster.cluster_id` | 稳定幂等键；同一批数据重复跑不变 |
| `phone` | 归一化后手机号（11 位） | 座机/科学计数法不入此字段，原始值仍在 `leads.csv` |
| `company_name` | **原始**公司名（最早那条） | 不写归一化结果，CRM 里要保留客户原文 |
| `owner` | 分配结果 | 仅写 `status=assigned` 的记录；未分配的不写 CRM |
| `source_lead_ids` | 合并前的全部线索 ID | 供 CRM 侧反查/对账 |
| `dedupe` | 判重证据摘要 | 让人知道这条为什么是合并的 |

## 3. 只写"已分配"，不写"待人工"

`out/crm_write_batch.jsonl` 只包含 `status=assigned` 的实体。以下三类**不写 CRM**：

- `pending_review`（判重未定）→ `out/review_queue.csv`
- `cross_region_conflict`（撞单）→ `out/arbitration_queue.csv`
- `no_region`（地域无法识别）→ `out/unrouted_queue.csv`

理由：宁可 CRM 里少几条，也不要把人工还没确认的归属写进正式系统。

## 4. 落地清单（下周三）

1. `src/leadpipe/sink.py` 的 `CrmApiSink.write` 实现为按上面的约定分批 POST，payload 复用 `DryRunSink._crm_payload`。
2. 新增 `--sink live` 开关（现在由槽位 `crm_write_api` 决定）：先对**测试租户**跑 10 条，比对回执。
3. 失败重试与 `failed.jsonl` 落盘；批次号写进 `audit/manifest.json`。
4. 生产首次只跑 dry-run 对账：本地 `crm_write_batch.jsonl` 与 CRM 实际写入逐条比对。
5. 槽位 `crm_write_api` 由 IT 填 `live` 后再切，代码不设默认值。

## 5. 需要 CRM 侧回答的问题

- 线索对象是否已有 `external_id` 类外部唯一键？没有的话用什么做幂等？
- `owner` 用什么标识（工号 / 邮箱 / ID）？当前我方写的是 `[reps]` 里的占位名册。
- 手机号是否允许作为唯一索引？同一手机号多联系人（同名不同号场景）在 CRM 侧怎么存？
- 大区字段是枚举还是组织架构引用？枚举值是否就是"华东/华南/华北"？
- 撞单仲裁结果最终写回 CRM 的哪个字段（线索归属 or 客户归属）？
