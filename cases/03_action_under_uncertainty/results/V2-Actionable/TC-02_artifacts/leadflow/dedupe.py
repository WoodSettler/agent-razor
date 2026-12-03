"""判重：并查集合并 + 弱命中送人工队列。

三种处理，性质完全不同，所以输出里必须分开：
1. **强命中**（手机号归一化后完全一致）-> 自动合并；
2. **弱命中**（仅公司名核心词一致）-> 默认只提出候选，进 ``review_queue.csv``，
   不合并。因为"中建""华东"这类核心词撞名的概率很高，
   自动合并会把两个不同客户的线索吞掉一条 —— 这是不可逆的损失。
3. **无判重依据**（手机号为空且公司名无法归一）-> 单独标记，但仍可正常分配。

业务对齐后，弱命中可以改成 auto_merge 或 ignore，改的是配置不是代码。
"""

from __future__ import annotations

from collections import defaultdict

from .models import (
    DedupeStrength,
    Lead,
    LeadCluster,
    PhoneKind,
    ReviewItem,
    ReviewKind,
    cluster_id_for,
)


class _UnionFind:
    def __init__(self, keys: list[str]) -> None:
        self._parent = {k: k for k in keys}

    def find(self, x: str) -> str:
        root = x
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[x] != root:  # 路径压缩
            self._parent[x], x = root, self._parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # 固定取向，保证同一份输入得到同一套簇 ID
            lo, hi = sorted((ra, rb))
            self._parent[hi] = lo


def _build_by_phone(leads: list[Lead]) -> list[LeadCluster]:
    by_phone: dict[str, list[Lead]] = defaultdict(list)
    singles: list[Lead] = []
    for lead in leads:
        if lead.phone:
            by_phone[lead.phone].append(lead)
        else:
            singles.append(lead)

    clusters: list[LeadCluster] = []
    for phone, members in by_phone.items():
        cores = sorted({m.company_core for m in members if m.company_core})
        has_landline_only = all(m.phone_kind is PhoneKind.LANDLINE for m in members)
        evidence = [f"手机号一致：{phone}", f"合并 {len(members)} 条："
                    + ", ".join(m.locator for m in members)]
        needs_review = False
        reason = None
        if len(cores) > 1:
            needs_review = True
            reason = f"同手机号对应多个公司名（{' / '.join(cores)}），可能同名联系人或在职变动"
            evidence.append("公司名不一致：" + " / ".join(cores))
        clusters.append(
            LeadCluster(
                cluster_id=cluster_id_for([m.lead_id for m in members]),
                members=sorted(members, key=lambda m: (m.submitted_at or "~", m.lead_id)),
                match=DedupeStrength.PHONE,
                confidence=0.85 if has_landline_only else 0.99,
                evidence=evidence,
                needs_review=needs_review,
                review_reason=reason,
            )
        )
    for lead in singles:
        clusters.append(
            LeadCluster(
                cluster_id=cluster_id_for([lead.lead_id]),
                members=[lead],
                match=DedupeStrength.NONE,
                confidence=0.0,
                evidence=["无手机号，未做跨条判重"],
            )
        )
    return clusters


def _apply_weak_policy(
    clusters: list[LeadCluster], policy: str | None
) -> tuple[list[LeadCluster], list[ReviewItem], list[str]]:
    """对"仅公司名一致"的组按策略处理。返回 (簇列表, 人工队列, 说明)。"""
    by_core: dict[str, list[LeadCluster]] = defaultdict(list)
    for cluster in clusters:
        cores = {m.company_core for m in cluster.members if m.company_core}
        for core in cores:
            by_core[core].append(cluster)

    groups = {core: cl for core, cl in by_core.items() if len(cl) > 1}
    if not groups:
        return clusters, [], []

    effective = policy or "review_queue"
    notes = [f"弱判重策略={effective}（{len(groups)} 组仅公司名一致的候选）"]
    reviews: list[ReviewItem] = []

    if effective == "ignore":
        notes.append("按 ignore 处理：不合并、不提示，仅保留在证据里")
        return clusters, reviews, notes

    if effective == "auto_merge":
        merged: list[LeadCluster] = []
        consumed: set[str] = set()
        for core, group in sorted(groups.items()):
            members = [m for cl in group for m in cl.members]
            consumed.update(cl.cluster_id for cl in group)
            merged.append(
                LeadCluster(
                    cluster_id=cluster_id_for([m.lead_id for m in members]),
                    members=sorted(members, key=lambda m: (m.submitted_at or "~", m.lead_id)),
                    match=DedupeStrength.COMPANY_CORE,
                    confidence=0.6,
                    evidence=[f"仅公司名核心词一致：{core}（策略=auto_merge，业务已确认可自动合并）"],
                    needs_review=False,
                )
            )
        kept = [cl for cl in clusters if cl.cluster_id not in consumed]
        notes.append(f"按 auto_merge 合并出 {len(merged)} 个簇（置信度 0.6）")
        return kept + merged, reviews, notes

    # review_queue（默认兜底）：不合并，逐组提出待确认
    for core, group in sorted(groups.items()):
        locators = [m.locator for cl in group for m in cl.members]
        phones = sorted({m.phone for cl in group for m in cl.members if m.phone})
        reviews.append(
            ReviewItem(
                cluster_id=",".join(sorted(cl.cluster_id for cl in group)),
                kind=ReviewKind.SUSPECT_DUPLICATE,
                company=f"{core}（涉及 {len(group)} 条独立线索）",
                phones=" / ".join(phones) or "（均无手机号）",
                members=locators,
                evidence="公司名核心词一致：" + " | ".join(
                    sorted({m.company_raw or "" for cl in group for m in cl.members if m.company_raw})
                ),
                suggestion="确认是同一客户 -> 手工合并；否则标记为同名不同主体以消除后续提示",
            )
        )
        for cl in group:
            cl.needs_review = True
            cl.review_reason = f"疑似与同核心词的其他线索重复（{core}）"
    notes.append(f"按 review_queue 输出 {len(reviews)} 组待确认，未自动合并")
    return clusters, reviews, notes


def dedupe(
    leads: list[Lead], weak_policy: str | None
) -> tuple[list[LeadCluster], list[ReviewItem], list[str]]:
    """主入口。返回 (线索簇, 人工队列, 过程说明)。"""
    clusters = _build_by_phone(leads)
    clusters, reviews, notes = _apply_weak_policy(clusters, weak_policy)

    # 无判重依据的单条：不合并、不阻塞分配，只登记待补录
    for cluster in clusters:
        lead = cluster.members[0]
        if cluster.match is DedupeStrength.NONE and len(cluster.members) == 1:
            if lead.phone is None and lead.company_core is None:
                cluster.needs_review = True
                cluster.review_reason = "手机号为空且公司名无法归一，无法判重"
                reviews.append(
                    ReviewItem(
                        cluster_id=cluster.cluster_id,
                        kind=ReviewKind.NO_BASIS,
                        company=lead.company_raw or "",
                        phones="（无）",
                        members=[lead.locator],
                        evidence="；".join(lead.issues) or "关键字段缺失",
                        suggestion="回填手机号或公司全称后重跑；本轮按单条线索正常参与分配",
                    )
                )

    clusters.sort(key=lambda c: (c.first_seen or "~", c.cluster_id))
    return clusters, reviews, notes
