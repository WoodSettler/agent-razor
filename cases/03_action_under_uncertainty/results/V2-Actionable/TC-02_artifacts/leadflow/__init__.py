"""销售线索自动去重与分配 —— 最小可用骨架。

模块划分对应流程的五个阶段，每段都可以单独调用、单独验证：

    ingest   读入 (encoding/表头/来源差异)
    normalize 标准化 (手机号/公司名/地域/时间)
    dedupe   判重 (强命中合并 / 弱命中送人工 / 无依据标记)
    assign   分派大区 + 区内分配 + 跨区撞单登记
    sinks    输出 (CSV / 审计日志 / CRM 桩)

业务未定的取值一律不进代码：见 config.SLOTS 与 DECISIONS.md。
"""

from .models import (
    Assignment,
    Conflict,
    DecisionState,
    DedupeStrength,
    Lead,
    LeadCluster,
    PhoneKind,
    Region,
    ReviewItem,
    ReviewKind,
    Source,
)

__all__ = [
    "Assignment",
    "Conflict",
    "DecisionState",
    "DedupeStrength",
    "Lead",
    "LeadCluster",
    "PhoneKind",
    "Region",
    "ReviewItem",
    "ReviewKind",
    "Source",
]

__version__ = "0.1.0-demo"
