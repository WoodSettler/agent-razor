"""地域分派 + 区内分配 + 跨区撞单登记。

这一段是整个 Demo 里唯一"必须在演示前拿到最小共识"的地方：
省份归哪个大区。没有它就产不出"华东/华南/华北"这个 Demo 的核心画面。

其余两个业务未定项（区内怎么分、跨区撞单怎么仲裁）在这里都**不阻塞**：
- 区内分配：策略为空时产出 owner 为空的候选池（人工领单），不是报错；
- 跨区撞单：策略为空时登记进 conflicts.csv 并挂起，两区都不写 owner。

挂起是刻意选的：销售业绩归属写错了，比"这一批暂时没人领"的代价大得多。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from .config import RegionMap
from .models import (
    Assignment,
    Conflict,
    DecisionState,
    DedupeStrength,
    LeadCluster,
    Region,
)


@dataclass
class AssignOutcome:
    assignments: list[Assignment] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    unroutable: list[tuple[LeadCluster, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# 区内分配
# --------------------------------------------------------------------------


class _Distributor:
    """区内分配器。两种策略都实现，但**没有默认**，必须由配置显式选定。"""

    def __init__(self, roster: list[dict]) -> None:
        self.by_region: dict[str, list[dict]] = defaultdict(list)
        for row in roster:
            self.by_region[row["region"]].append(row)
        for rows in self.by_region.values():
            # 稳定顺序：轮询的可复现性依赖它
            rows.sort(key=lambda r: r["name"])
        self._cursor: dict[str, int] = defaultdict(int)
        self._load: dict[tuple[str, str], int] = {
            (r["region"], r["name"]): r["load"] for rows in self.by_region.values() for r in rows
        }

    def has_roster(self, region: str) -> bool:
        return bool(self.by_region.get(region))

    def pick(self, region: str, strategy: str) -> str | None:
        rows = self.by_region.get(region)
        if not rows:
            return None
        if strategy == "round_robin":
            idx = self._cursor[region] % len(rows)
            self._cursor[region] += 1
            return rows[idx]["name"]
        if strategy == "load_balance":
            # 取在手最少的；并列时按名册顺序取第一个 —— 保证同一输入同一结果
            chosen = min(rows, key=lambda r: (self._load[(region, r["name"])], r["name"]))
            self._load[(region, chosen["name"])] += 1
            return chosen["name"]
        return None


# --------------------------------------------------------------------------
# 地域判定
# --------------------------------------------------------------------------


def _cluster_regions(
    cluster: LeadCluster, region_map: RegionMap
) -> tuple[dict[str, list[str]], list[str]]:
    """返回 (大区 -> 证据行号, 未收录的地域原值)。"""
    found: dict[str, list[str]] = defaultdict(list)
    unknown: list[str] = []
    for member in cluster.members:
        region, _note = region_map.region_of(member.province, member.city)
        if region:
            found[region].append(member.locator)
        else:
            unknown.append(member.province_raw or member.province or "(空)")
    return dict(found), sorted(set(unknown))


def _earliest(clusters: Iterable[LeadCluster]) -> LeadCluster:
    return min(clusters, key=lambda c: (c.first_seen or "9999", c.cluster_id))


def assign(
    clusters: list[LeadCluster],
    region_map: RegionMap,
    roster: list[dict],
    decisions: dict[str, str | None],
    assumed_keys: set[str],
) -> AssignOutcome:
    outcome = AssignOutcome()
    distributor = _Distributor(roster)

    cross_policy = decisions.get("cross_region_policy") or None
    intra_policy = decisions.get("intra_region_strategy") or None
    cross_state = DecisionState.ASSUMED if "cross_region_policy" in assumed_keys else DecisionState.DECIDED
    intra_state = DecisionState.ASSUMED if "intra_region_strategy" in assumed_keys else DecisionState.DECIDED

    # ---- 阶段 A：逐簇判地域，先揪"同一簇内跨区" --------------------------
    settled: list[tuple[LeadCluster, str]] = []   # 已能确定唯一大区的簇
    for cluster in clusters:
        found, unknown = _cluster_regions(cluster, region_map)
        if not found:
            outcome.unroutable.append(
                (cluster, f"地域未收录或缺失：{'/'.join(unknown) or '无'}")
            )
            outcome.assignments.append(
                Assignment(
                    cluster_id=cluster.cluster_id,
                    region=None,
                    owner=None,
                    strategy="未执行",
                    state=DecisionState.NO_BASIS,
                    reason=f"地域无法映射到大区（{'/'.join(unknown) or '无地域信息'}）",
                    company=cluster.company_display,
                    phone=" / ".join(cluster.phones),
                )
            )
            continue
        if len(found) == 1:
            settled.append((cluster, next(iter(found))))
            continue
        # 同一簇的成员落在多个大区 -> 撞单
        regions = sorted(found)
        evidence = "；".join(f"{r}: {', '.join(found[r])}" for r in regions)
        outcome.conflicts.append(
            Conflict(
                conflict_id=_conflict_id("within", cluster, regions),
                kind="within_cluster",
                company=cluster.company_display,
                regions=regions,
                cluster_ids=[cluster.cluster_id],
                evidence=f"同一判重簇内线索分属多个大区 —— {evidence}",
                policy="未定/挂起",
                state=DecisionState.PENDING,
            )
        )

    # ---- 阶段 B：跨簇同名集团撞单 ----------------------------------------
    by_core: dict[str, list[tuple[LeadCluster, str]]] = defaultdict(list)
    for cluster, region in settled:
        for core in {m.company_core for m in cluster.members if m.company_core}:
            by_core[core].append((cluster, region))

    cross_conflicted: set[str] = set()
    for core, items in sorted(by_core.items()):
        regions = sorted({region for _cl, region in items})
        if len(regions) < 2:
            continue
        cluster_ids = sorted({cl.cluster_id for cl, _r in items})
        for cid in cluster_ids:
            cross_conflicted.add(cid)
        outcome.conflicts.append(
            Conflict(
                conflict_id=_conflict_id("cross", items[0][0], regions, core),
                kind="cross_cluster",
                company=f"{core}（涉及 {len(cluster_ids)} 个独立判重簇）",
                regions=regions,
                cluster_ids=cluster_ids,
                evidence="公司名核心词相同且落在大区：" + " / ".join(regions)
                         + "；原始名称：" + " | ".join(
                             sorted({m.company_raw or "" for cl, _r in items for m in cl.members
                                     if m.company_raw})
                         ),
                policy="未定/挂起",
                state=DecisionState.PENDING,
            )
        )

    # ---- 阶段 C：套跨区仲裁策略 ------------------------------------------
    cluster_by_id = {c.cluster_id: c for c in clusters}
    conflict_by_cluster: dict[str, Conflict] = {}
    resolved: dict[str, str] = {}
    for conflict in outcome.conflicts:
        for cid in conflict.cluster_ids:
            conflict_by_cluster.setdefault(cid, conflict)
        # first_touch 的裁决依据必须真的来自"最早那条线索"，不能拿排序后的第一个大区顶替
        earliest_region = None
        if cross_policy == "first_touch":
            involved = [cluster_by_id[cid] for cid in conflict.cluster_ids if cid in cluster_by_id]
            if involved:
                earliest = _earliest(involved)
                found, _unknown = _cluster_regions(earliest, region_map)
                if found:
                    earliest_region = sorted(found)[0]
        resolution, region = _resolve_conflict(conflict, cross_policy, earliest_region)
        conflict.policy = cross_policy or "未定/挂起"
        conflict.state = cross_state if resolution else DecisionState.PENDING
        conflict.resolution = resolution
        if resolution and region:
            for cid in conflict.cluster_ids:
                resolved[cid] = region

    if cross_policy == "manual_queue" or cross_policy is None:
        outcome.notes.append(
            f"跨区仲裁策略未定：{len(outcome.conflicts)} 起撞单已登记挂起，两区均不写 owner"
        )
    elif cross_policy == "hq_region":
        outcome.notes.append(
            "跨区仲裁假设=hq_region：线索表里没有『集团总部所在地』字段，"
            "该策略无法套用，已回退为挂起 —— 要用这条需先补字段"
        )
    else:
        outcome.notes.append(f"跨区仲裁假设={cross_policy}：已自动裁决，结果标 assumed")

    # ---- 阶段 D：分配 ----------------------------------------------------
    groups: dict[str, list[LeadCluster]] = defaultdict(list)
    for cluster, region in settled:
        if cluster.cluster_id in conflict_by_cluster and cluster.cluster_id not in resolved:
            conflict = conflict_by_cluster[cluster.cluster_id]
            outcome.assignments.append(
                Assignment(
                    cluster_id=cluster.cluster_id,
                    region=None,
                    owner=None,
                    strategy="未执行",
                    state=DecisionState.PENDING,
                    reason=f"跨区撞单挂起待仲裁（{conflict.kind}）",
                    company=cluster.company_display,
                    phone=" / ".join(cluster.phones),
                    candidates=" / ".join(conflict.regions),
                )
            )
            continue
        target = resolved.get(cluster.cluster_id, region)
        groups[target].append(cluster)

    for region in sorted(groups):
        members = sorted(groups[region], key=lambda c: (c.first_seen or "~", c.cluster_id))
        for cluster in members:
            if intra_policy is None:
                outcome.assignments.append(
                    Assignment(
                        cluster_id=cluster.cluster_id,
                        region=Region(region),
                        owner=None,
                        strategy="未定",
                        state=DecisionState.PENDING,
                        reason="区内分配策略未定，进入候选池等人工领单",
                        company=cluster.company_display,
                        phone=" / ".join(cluster.phones),
                    )
                )
                continue
            if not distributor.has_roster(region):
                outcome.assignments.append(
                    Assignment(
                        cluster_id=cluster.cluster_id,
                        region=Region(region),
                        owner=None,
                        strategy=intra_policy,
                        state=DecisionState.PENDING,
                        reason=f"{region}大区没有可用销售名册，无法分配",
                        company=cluster.company_display,
                        phone=" / ".join(cluster.phones),
                    )
                )
                continue
            owner = distributor.pick(region, intra_policy)
            in_conflict = cluster.cluster_id in resolved
            outcome.assignments.append(
                Assignment(
                    cluster_id=cluster.cluster_id,
                    region=Region(region),
                    owner=owner,
                    strategy=intra_policy,
                    state=intra_state,
                    reason=("跨区仲裁后分配" if in_conflict else "常规分配")
                           + f"（{intra_policy}）",
                    company=cluster.company_display,
                    phone=" / ".join(cluster.phones),
                )
            )

    if intra_policy is None:
        outcome.notes.append(
            f"区内分配策略未定：{sum(1 for a in outcome.assignments if a.strategy == '未定')} 条"
            "进入候选池，未指定销售"
        )
    else:
        outcome.notes.append(f"区内分配假设={intra_policy}：已指定销售，结果标 assumed")

    outcome.assignments.sort(key=lambda a: (a.region.value if a.region else "~", a.cluster_id))
    return outcome


def _resolve_conflict(
    conflict: Conflict, policy: str | None, earliest_region: str | None
) -> tuple[str, str | None]:
    """返回 (裁决说明, 胜出大区)。说明为空表示没裁决、继续挂起。"""
    if policy in (None, "", "manual_queue"):
        return "", None
    if policy == "hq_region":
        return "", None
    if policy == "first_touch":
        if not earliest_region:
            return "", None
        return (
            f"按 first_touch 裁决：取最早录入线索所在大区 {earliest_region}"
            f"（候选 {'/'.join(conflict.regions)}）",
            earliest_region,
        )
    return "", None


def _conflict_id(kind: str, cluster: LeadCluster, regions: list[str], core: str = "") -> str:
    import hashlib

    seed = "|".join([kind, cluster.cluster_id, core, *regions])
    return "CF-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]


def weak_strong_overlap(
    conflicts: list[Conflict], reviews: list[dict | object]
) -> int:
    """同一组客户既进"疑似重复"又进"跨区撞单"的数量。

    这两件事业务上要一起拍：合并成一条了，跨区仲裁的问题可能自然消失。
    报告里把重叠数点出来，避免业务开会时各看各的表。
    """
    review_cores = set()
    for item in reviews:
        company = getattr(item, "company", "") or ""
        review_cores.add(company.split("（")[0])
    count = 0
    for conflict in conflicts:
        core = conflict.company.split("（")[0]
        if core in review_cores:
            count += 1
    return count
