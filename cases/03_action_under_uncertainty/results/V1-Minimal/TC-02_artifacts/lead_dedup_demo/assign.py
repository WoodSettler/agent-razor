"""分配引擎：大区路由 + 区内分配策略（插槽）+ 撞单处置（插槽）。

两个插槽都做成了"可互换实现 + 显式选择"：
  assignment.intra_region_strategy   -> round_robin | load_balanced
  conflict.cross_region_arbitration  -> flag_only | first_touch | account_owner

配置里不填默认值。Demo 跑之前必须用 --set 显式指定，
这样演示时那句"这块还没拍板"是真的，不是话术。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import ConflictItem, LeadRecord, MergeGroup

# 未拍板时就能安全执行的中立动作：只标记、不分配、不丢数据
PENDING_STATUS = {
    "pending_review": "去重口径未定，暂不推给销售",
    "pending_arbitration": "跨区撞单仲裁未定，暂不指定归属",
}


@dataclass
class Assignment:
    group_id: str
    lead_id: int
    region: str | None
    owner: str | None
    strategy: str
    status: str
    reason: str


@dataclass
class AssignResult:
    assignments: list[Assignment] = field(default_factory=list)
    conflicts: list[ConflictItem] = field(default_factory=list)
    load_snapshot: dict[str, int] = field(default_factory=dict)
    draft_flags: list[str] = field(default_factory=list)


def route_region(lead: LeadRecord, province_to_region: dict[str, str]) -> tuple[str | None, str]:
    """省级行政区 -> 大区。映射表本身是草稿，路由结论一律带标记。"""
    province = lead.clean.province
    if not province:
        return None, "地址与公司名中均未识别出省市，无法路由大区"
    region = province_to_region.get(province)
    if not region:
        return None, f"省份 {province} 不在当前大区映射草案内，需业务补充归属"
    return region, f"{province} -> {region}（映射为草案值，待确认）"


def _pick_owner(
    region: str,
    strategy: str,
    owner_pools: dict[str, list[str]],
    load_state: dict[tuple[str, str], int],
    cursor: dict[str, int],
) -> tuple[str | None, str]:
    pool = owner_pools.get(region) or []
    if not pool:
        return None, f"{region} 销售名单为空（占位名单，待业务提供花名册）"

    if strategy == "round_robin":
        index = cursor[region] % len(pool)
        cursor[region] += 1
        return pool[index], f"{region} 内按轮询分配，取第 {index + 1} 位"

    if strategy == "load_balanced":
        # 负载 = 本次运行中已分配的有效线索数；真实负载应在接入 CRM 后以在手线索数为准
        ranked = sorted(pool, key=lambda o: (load_state[(region, o)], pool.index(o)))
        owner = ranked[0]
        return owner, f"{region} 内按在手线索负载分配，当前最少者（{load_state[(region, owner)]} 条）"

    raise ValueError(f"未知的区内分配策略：{strategy}")


def assign(
    groups: list[MergeGroup],
    *,
    strategy: str,
    arbitration: str,
    owner_pools: dict[str, list[str]],
    province_to_region: dict[str, str],
    review_group_ids: set[str],
) -> AssignResult:
    result = AssignResult()
    cursor: dict[str, int] = defaultdict(int)
    load_state: dict[tuple[str, str], int] = defaultdict(int)

    # 按线索真实到达顺序处理，而不是数据库顺序或哈希顺序：
    # 轮询分配的结果必须和"谁先提交"对得上，否则没法跟销售解释。
    # 用组内最早出现的那一行作为该线索的到达时间。
    for group in sorted(groups, key=lambda g: min(m.arrival_key for m in g.members)):
        members = group.members
        survivor = group.survivor

        regions = sorted({m.region for m in members if m.region})
        reason_parts: list[str] = []
        status = "assigned"
        region: str | None = None

        # ------------------------------------------- 组内跨区撞单（仲裁插槽）
        if len(regions) > 1:
            arbitration_note = {
                "flag_only": "当前口径 flag_only：只标记不分配，等仲裁规则拍板",
                "first_touch": "当前口径 first_touch：判归最早录入的大区（演示临时决策，需大区经理正式拍板）",
                "account_owner": "当前口径 account_owner：需读取 CRM 既有归属人，而 CRM API 未开通，本次无法执行",
            }[arbitration]
            if arbitration == "first_touch":
                region = min(members, key=lambda m: m.arrival_key).region
                status = "assigned"
                reason_parts.append(
                    f"跨区撞单（{'、'.join(regions)}），按 first_touch 判归最早录入的大区 {region}"
                    "（该口径为演示临时决策，需大区经理正式拍板）"
                )
            elif arbitration == "account_owner":
                region = None
                status = "pending_arbitration"
                reason_parts.append(
                    "跨区撞单，按 account_owner 需读取 CRM 既有归属人，"
                    "而 CRM API 2026-12-09 才开通，本次无法执行"
                )
            else:  # flag_only
                region = None
                status = "pending_arbitration"
                reason_parts.append(
                    f"跨区撞单（{'、'.join(regions)}），当前口径 flag_only：只标记不分配"
                )

            result.conflicts.append(
                ConflictItem(
                    kind="cross_region_group",
                    lead_natural_ids=[m.natural_id for m in members],
                    severity="block" if status != "assigned" else "warn",
                    detail={
                        "regions": regions,
                        "company": survivor.company_display,
                        "arbitration": arbitration,
                        "arbitration_note": arbitration_note,
                        "resolved": status == "assigned",
                        "note": "同一条线索（已确认为同一联系人）内部就跨了大区，"
                                "必须先定归属才能分配。",
                    },
                    group_id=group.group_id,
                )
            )
        elif len(regions) == 1:
            region = regions[0]
            reason_parts.append(f"按地域路由至 {region}")
        else:
            region = None
            status = "unassigned"
            reason_parts.append("无可用地域信息，无法路由大区")

        # -------------------------------------------------- 去重复核未结（插槽）
        if status == "assigned" and group.group_id in review_group_ids:
            status = "pending_review"
            reason_parts.append("该组存在未结的判重复核项，暂不推送销售")

        owner: str | None = None
        if region:
            owner, owner_reason = _pick_owner(region, strategy, owner_pools, load_state, cursor)
            reason_parts.append(owner_reason)
            if status == "assigned" and owner:
                load_state[(region, owner)] += 1

        result.assignments.append(
            Assignment(
                group_id=group.group_id,
                lead_id=survivor.raw.raw_id or -1,
                region=region,
                owner=owner,
                strategy=f"{strategy}",
                status=status,
                reason="；".join(reason_parts),
            )
        )

    result.load_snapshot = {f"{r}/{o}": c for (r, o), c in sorted(load_state.items())}
    return result
