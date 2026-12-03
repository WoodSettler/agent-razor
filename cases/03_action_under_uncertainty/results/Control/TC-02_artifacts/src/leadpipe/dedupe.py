"""判重：手机号 / 公司名 双键 + 并查集合并 + 证据链。

规则分层（这是业务能逐条拍板的最小颗粒度）：
  L1 手机号一致              → 自动合并，置信度 1.0
  L2 公司名归一后完全一致，且至少一侧无手机号 → 由槽位 phone_empty_name_only 决定
  L3 公司名归一后完全一致，但两侧手机号不同   → 绝不自动合并（可能是集团多联系人，也可能是脏数据）
  L4 公司名"像"（简称 vs 全称）              → 只出复核建议，从不自动合并

生产量级注意：L4 走 blocking（首字符分桶）而不是全量两两比较；3 万条量级下
blocking 后候选对仍在可接受范围。存量清洗若要上，复用同一套证据结构即可。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import combinations
from typing import Callable, Iterable, Sequence

from .models import (
    ClusterStatus,
    CompanyConflict,
    ConflictReason,
    Lead,
    LeadCluster,
    MatchEvidence,
    MatchMethod,
    Region,
)

NAME_ONLY_POLICIES = ("auto_merge_exact", "review_queue", "drop")


class UnionFind:
    def __init__(self, ids: Iterable[str]) -> None:
        self._parent = {i: i for i in ids}

    def find(self, node: str) -> str:
        parent = self._parent
        root = node
        while parent[root] != root:
            root = parent[root]
        while parent[node] != root:      # 路径压缩
            parent[node], node = root, parent[node]
        return root

    def union(self, left: str, right: str) -> None:
        lroot, rroot = self.find(left), self.find(right)
        if lroot != rroot:
            self._parent[max(lroot, rroot)] = min(lroot, rroot)   # 取字典序小的当根 → 结果稳定

    def groups(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for node in self._parent:
            out.setdefault(self.find(node), []).append(node)
        return {root: sorted(members) for root, members in out.items()}


@dataclass
class DedupeOutcome:
    clusters: list[LeadCluster]
    evidence: list[MatchEvidence]
    company_conflicts: list[CompanyConflict]
    stats: dict[str, int] = field(default_factory=dict)


def _group_by(items: Sequence[Lead], key: Callable[[Lead], str | None]) -> dict[str, list[Lead]]:
    groups: dict[str, list[Lead]] = {}
    for item in items:
        value = key(item)
        if value:
            groups.setdefault(value, []).append(item)
    return groups


def _region_of(lead: Lead) -> Region | None:
    return lead.region_hint


def cluster_leads(
    leads: Sequence[Lead],
    *,
    name_only_policy: str,
    fuzzy_threshold: float,
) -> DedupeOutcome:
    if name_only_policy not in NAME_ONLY_POLICIES:
        raise ValueError(f"未知的 name_only_policy: {name_only_policy!r}，允许 {NAME_ONLY_POLICIES}")

    by_id = {lead.lead_id: lead for lead in leads}
    uf = UnionFind(by_id)
    evidence: list[MatchEvidence] = []
    conflict_pairs: list[tuple[str, str, str]] = []   # company, left_lead, right_lead
    counters = {"phone_merges": 0, "company_auto_merges": 0, "name_only_review": 0,
                "same_name_diff_phone": 0, "fuzzy_suggestions": 0}

    # ---- L1 手机号 ------------------------------------------------------- #
    for phone, members in _group_by(leads, lambda l: l.phone_canonical).items():
        anchor = members[0]
        for other in members[1:]:
            if uf.find(anchor.lead_id) == uf.find(other.lead_id):
                continue
            uf.union(anchor.lead_id, other.lead_id)
            counters["phone_merges"] += 1
            evidence.append(MatchEvidence(
                anchor.lead_id, other.lead_id, MatchMethod.PHONE_EXACT, phone, 1.0,
                "手机号归一后一致",
            ))

    # ---- L2 / L3 公司名归一后完全一致 ------------------------------------ #
    for company, members in _group_by(leads, lambda l: l.company_canonical).items():
        if len(members) < 2:
            continue
        for left, right in combinations(members, 2):
            if uf.find(left.lead_id) == uf.find(right.lead_id):
                continue
            both_have_phone = left.has_phone and right.has_phone
            if both_have_phone:
                # 同名不同号：先记嫌疑，跨区/同区由簇级地域判定后交给 arbitrate
                counters["same_name_diff_phone"] += 1
                conflict_pairs.append((company, left.lead_id, right.lead_id))
                continue

            if name_only_policy == "auto_merge_exact":
                uf.union(left.lead_id, right.lead_id)
                counters["company_auto_merges"] += 1
                evidence.append(MatchEvidence(
                    left.lead_id, right.lead_id, MatchMethod.COMPANY_NORM_EXACT, company, 0.9,
                    "公司名归一后一致（槽位 phone_empty_name_only=auto_merge_exact）",
                ))
            elif name_only_policy == "review_queue":
                counters["name_only_review"] += 1
                note = "公司名一致但一侧缺手机号，按当前结论只出复核、不自动合并"
                evidence.append(MatchEvidence(
                    left.lead_id, right.lead_id, MatchMethod.COMPANY_NORM_EXACT, company, 0.7, note,
                ))
                evidence.append(MatchEvidence(
                    right.lead_id, left.lead_id, MatchMethod.COMPANY_NORM_EXACT, company, 0.7, note,
                ))
            # drop：不合并、不留证据（按结论视为两条独立线索）

    # ---- L4 简称 vs 全称：只给复核建议 ----------------------------------- #
    # blocking 用 2-gram 倒排：简称"云启网络"与全称"杭州云启网络科技"共享 云启/启网/网络，
    # 首字符分桶会漏掉这种情况，2-gram 不会；3 万条量级下候选集仍然可控。
    name_only = [lead for lead in leads if not lead.has_phone and lead.has_company]
    index: dict[str, list[Lead]] = {}
    for lead in name_only:
        for gram in _bigrams(lead.company_canonical):
            index.setdefault(gram, []).append(lead)
    seen_pairs: set[tuple[str, str]] = set()
    for bucket in index.values():
        if len(bucket) < 2:
            continue
        for left, right in combinations(bucket, 2):
            pair = tuple(sorted((left.lead_id, right.lead_id)))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            if left.company_canonical == right.company_canonical:
                continue
            score = _similarity(left.company_canonical, right.company_canonical)
            if score < fuzzy_threshold:
                continue
            counters["fuzzy_suggestions"] += 1
            note = f"公司名相似度 {score:.2f}（简称/全称疑似同一家），需人工确认"
            evidence.append(MatchEvidence(
                left.lead_id, right.lead_id, MatchMethod.COMPANY_FUZZY,
                f"{left.company_canonical}~{right.company_canonical}", score, note,
            ))
            evidence.append(MatchEvidence(
                right.lead_id, left.lead_id, MatchMethod.COMPANY_FUZZY,
                f"{left.company_canonical}~{right.company_canonical}", score, note,
            ))

    # ---- 组装簇 ---------------------------------------------------------- #
    evidence_by_lead: dict[str, list[MatchEvidence]] = {}
    for item in evidence:
        evidence_by_lead.setdefault(item.left_id, []).append(item)

    clusters: list[LeadCluster] = []
    lead_to_cluster: dict[str, str] = {}
    for members in uf.groups().values():
        cluster_id = LeadCluster.make_id(members)
        lead_to_cluster.update({m: cluster_id for m in members})
        own_evidence = [e for m in members for e in evidence_by_lead.get(m, [])]
        auto_evidence = [e for e in own_evidence if e.method is MatchMethod.PHONE_EXACT
                         or (e.method is MatchMethod.COMPANY_NORM_EXACT and e.confidence >= 0.9)]
        review_signal = any(
            e.method is MatchMethod.COMPANY_FUZZY
            or (e.method is MatchMethod.COMPANY_NORM_EXACT and e.confidence < 0.9)
            for e in own_evidence
        )
        if len(members) == 1 and not review_signal:
            status = ClusterStatus.SINGLETON
        elif review_signal:
            status = ClusterStatus.NEEDS_REVIEW
        else:
            status = ClusterStatus.AUTO_MERGED

        regions = {_region_of(by_id[m]) for m in members} - {None}
        clusters.append(LeadCluster(
            cluster_id=cluster_id,
            lead_ids=sorted(members),
            status=status,
            matched_by={e.method for e in auto_evidence},
            confidence=min((e.confidence for e in auto_evidence), default=1.0),
            evidence=own_evidence,
            region=next(iter(regions)) if len(regions) == 1 else None,
            region_candidates=regions,
        ))
    clusters.sort(key=lambda c: c.cluster_id)

    conflicts = _build_company_conflicts(
        conflict_pairs, lead_to_cluster,
        {c.cluster_id: c.region_candidates for c in clusters},
    )
    return DedupeOutcome(clusters=clusters, evidence=evidence,
                         company_conflicts=conflicts, stats=counters)


def _build_company_conflicts(
    pairs: Sequence[tuple[str, str, str]],
    lead_to_cluster: dict[str, str],
    cluster_regions: dict[str, set[Region]],
) -> list[CompanyConflict]:
    """同名不同号按公司聚合，原因在**簇级**判定。

    逐条线索对判定会自相矛盾：同一集团在上海和广东各有联系人时，
    "上海↔罗宾(广东)"看似跨区、"广东↔罗宾"又看似同区。所以先合并到公司粒度，
    再看涉及的所有簇一共跨几个大区。
    """
    grouped: dict[str, set[str]] = {}
    for company, left, right in pairs:
        grouped.setdefault(company, set()).update({lead_to_cluster[left], lead_to_cluster[right]})
    out: list[CompanyConflict] = []
    for company, ids in grouped.items():
        regions = {region for cid in ids for region in cluster_regions.get(cid, set())}
        reason = (ConflictReason.SAME_COMPANY_DIFF_PHONE_CROSS_REGION if len(regions) > 1
                  else ConflictReason.SAME_COMPANY_DIFF_PHONE_SAME_REGION)
        out.append(CompanyConflict(company_canonical=company, cluster_ids=sorted(ids), reason=reason))
    out.sort(key=lambda c: (c.company_canonical, c.reason.value))
    return out


def _bigrams(text: str) -> list[str]:
    if len(text) < 2:
        return [text]
    return [text[i:i + 2] for i in range(len(text) - 1)]


def _similarity(left: str, right: str) -> float:
    if left in right or right in left:
        shorter, longer = sorted((left, right), key=len)
        return max(0.9, len(shorter) / len(longer))
    return SequenceMatcher(None, left, right).ratio()
