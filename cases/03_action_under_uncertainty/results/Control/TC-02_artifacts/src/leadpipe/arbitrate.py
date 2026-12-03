"""跨区撞单仲裁。

当前策略槽位未拍板，所以默认动作只有一种安全的：**不猜，进仲裁队列**。
三种候选策略的实现状态：
  manual_queue        → 已实现（默认假定）：全部冲突进 arbitration_queue.csv，不分配负责人
  first_touch_wins    → 已实现：按最早接触时间判归属，冲突仍留痕
  group_account_owner → 未实现：需要集团客户主数据（谁是大区账户 owner），等业务给数据源
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime as _dt

from .models import (
    ArbitrationCase,
    ClusterStatus,
    CompanyConflict,
    ConflictReason,
    Lead,
    LeadCluster,
    Region,
    digest,
)

ARBITRATION_POLICIES = ("manual_queue", "first_touch_wins", "group_account_owner")

_MAX_DT = _dt.max   # 无提交时间的线索排最后


@dataclass
class ArbitrationOutcome:
    cases: list[ArbitrationCase] = field(default_factory=list)
    blocked_cluster_ids: set[str] = field(default_factory=set)
    forced_region: dict[str, Region] = field(default_factory=dict)
    notes_by_cluster: dict[str, list[str]] = field(default_factory=dict)


def arbitrate(
    clusters: list[LeadCluster],
    leads_by_id: dict[str, Lead],
    company_conflicts: list[CompanyConflict],
    *,
    policy: str,
) -> ArbitrationOutcome:
    if policy not in ARBITRATION_POLICIES:
        raise ValueError(f"未知仲裁策略 {policy!r}，允许 {ARBITRATION_POLICIES}")
    if policy == "group_account_owner":
        raise NotImplementedError(
            "group_account_owner 需要集团客户主数据（集团名 → 大区账户 owner 映射），"
            "该数据源尚未提供，见 docs/decision-slots.md 槽位 cross_region_arbitration"
        )

    by_id = {c.cluster_id: c for c in clusters}
    outcome = ArbitrationOutcome()

    # 信号一：同一个簇里的线索落到了不同大区（如同一手机号在两地都留了资料）
    for cluster in clusters:
        if len(cluster.region_candidates) > 1:
            regions = sorted(cluster.region_candidates, key=lambda r: r.value)
            case = _make_case(
                ConflictReason.MULTI_REGION_IN_CLUSTER, [cluster.cluster_id], regions,
                f"同一去重簇内线索分布在大区 {[r.value for r in regions]}，无法唯一归属",
            )
            _apply(outcome, case, [cluster.cluster_id], policy, leads_by_id, by_id)
            cluster.notes.append("跨区撞单：簇内线索跨大区")

    # 信号二：同名不同手机号（集团多联系人 / 脏数据），一律不自动合并
    for conflict in company_conflicts:
        if conflict.reason is ConflictReason.SAME_COMPANY_DIFF_PHONE_SAME_REGION:
            # 同区同名不同号：不涉及跨区仲裁，转人工确认为"一家两联系人"还是"两家"
            for cid in conflict.cluster_ids:
                by_id[cid].status = ClusterStatus.NEEDS_REVIEW
                by_id[cid].notes.append("同区同名不同手机号，待人工确认是否同一家")
            continue

        regions = sorted(
            {r for cid in conflict.cluster_ids for r in by_id[cid].region_candidates},
            key=lambda r: r.value,
        )
        case = _make_case(
            conflict.reason, conflict.cluster_ids, regions,
            f"公司「{conflict.company_canonical}」对应 {len(conflict.cluster_ids)} 个不同手机号线索"
            f"，归属大区 {[r.value for r in regions] or ['未知']}",
        )
        _apply(outcome, case, conflict.cluster_ids, policy, leads_by_id, by_id)
        for cid in conflict.cluster_ids:
            by_id[cid].notes.append("同名不同手机号，未自动合并")

    return outcome


def _make_case(
    reason: ConflictReason,
    cluster_ids: list[str],
    regions: list[Region],
    detail: str,
) -> ArbitrationCase:
    ordered = sorted(cluster_ids)
    return ArbitrationCase(
        case_id=f"A-{digest(reason.value, *ordered, size=10)}",
        reason=reason,
        cluster_ids=ordered,
        regions=list(regions),
        detail=detail,
    )


def _apply(
    outcome: ArbitrationOutcome,
    case: ArbitrationCase,
    cluster_ids: list[str],
    policy: str,
    leads_by_id: dict[str, Lead],
    by_id: dict[str, LeadCluster],
) -> None:
    outcome.cases.append(case)
    if policy == "manual_queue":
        outcome.blocked_cluster_ids.update(cluster_ids)
        return

    # first_touch_wins：取所有相关线索里最早 contact 时间所在的大区
    first_lead = min(
        (leads_by_id[lid] for cid in cluster_ids for lid in by_id[cid].lead_ids),
        key=lambda lead: (lead.created_at is None, lead.created_at or _MAX_DT, lead.lead_id),
    )
    winner = first_lead.region_hint
    if winner is None:
        outcome.blocked_cluster_ids.update(cluster_ids)
        outcome.notes_by_cluster.setdefault(cluster_ids[0], []).append("首次接触线索无地域，转人工")
        return
    case.detail += f"；按 first_touch_wins 判归 {winner.value}（首次接触 {first_lead.lead_id}）"
    for cid in cluster_ids:
        outcome.forced_region[cid] = winner
        outcome.notes_by_cluster.setdefault(cid, []).append(f"按首次接触判归 {winner.value}")
