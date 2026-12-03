"""判重：阻塞分桶 + 并查集聚类。

机制（固定）：
  * 用"强键"（有效手机号）和"全称键"（公司全称规范化）做阻塞分桶，桶内两两合并；
  * 合并用并查集，允许传递合并（A-B 同公司、B-C 同手机 => A/B/C 一条线索）；
  * 传递合并主动暴露风险：合并后出现两个不同有效手机号 -> 置信度降级为人工；
  * 简称、无键、分公司/集团客户这些"口径未对齐"的情况，一律不猜，
    只产出待办 + 候选证据，交给人工。

取值（可变）全部来自 config，见 config/demo.toml。
"""
from __future__ import annotations

import hashlib
from typing import Any, Iterable

from .models import Cluster, Confidence, NormalizedLead, Rule


class _DSU:
    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self._parent.setdefault(x, x)

    def find(self, x: str) -> str:
        self._parent.setdefault(x, x)
        root = x
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[x] != root:      # 路径压缩
            self._parent[x], x = root, self._parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[rb] = ra


def _cluster_id(member_ids: Iterable[str]) -> str:
    """由成员行号推导，保证同样的输入得到同样的 ID（可重跑、可对比）。"""
    h = hashlib.sha1("\n".join(sorted(member_ids)).encode("utf-8")).hexdigest()
    return f"C{h[:6]}"


def _share_key(values: list[str]) -> bool:
    seen: set[str] = set()
    for v in values:
        if v in seen:
            return True
        seen.add(v)
    return False


def build_clusters(
    leads: list[NormalizedLead],
    dedup_cfg: dict[str, Any],
    shortname_policy: str,
) -> list[Cluster]:
    min_len = int(dedup_cfg.get("min_company_len", 4))
    use_phone = bool(dedup_cfg.get("phone_exact", True))
    use_company = bool(dedup_cfg.get("company_full_exact", True))
    chain_to_review = bool(dedup_cfg.get("chain_conflict_to_review", True))
    shortname_merges = shortname_policy == "exact_shortname_merge"

    dsu = _DSU()
    for lead in leads:
        dsu.add(lead.row_id)

    phone_buckets: dict[str, list[NormalizedLead]] = {}
    company_buckets: dict[str, list[NormalizedLead]] = {}

    for lead in leads:
        if use_phone and lead.phone_valid and lead.phone:
            phone_buckets.setdefault(lead.phone, []).append(lead)

        key = lead.company_norm
        if not use_company or not key or len(key) < min_len:
            continue
        # 简称默认不参与全称键；分公司键天然与总公司不同，不会误合
        if lead.is_shortname and not shortname_merges:
            continue
        company_buckets.setdefault(key, []).append(lead)

    for bucket in phone_buckets.values():
        for other in bucket[1:]:
            dsu.union(bucket[0].row_id, other.row_id)
    for bucket in company_buckets.values():
        for other in bucket[1:]:
            dsu.union(bucket[0].row_id, other.row_id)

    grouped: dict[str, list[NormalizedLead]] = {}
    for lead in leads:
        grouped.setdefault(dsu.find(lead.row_id), []).append(lead)

    clusters = [
        _classify(members, chain_to_review, shortname_merges)
        for members in grouped.values()
    ]
    clusters.sort(key=lambda c: c.cluster_id)
    return clusters


def _classify(
    members: list[NormalizedLead],
    chain_to_review: bool,
    shortname_merges: bool,
) -> Cluster:
    members = sorted(members, key=lambda m: (m.raw.source, m.raw.row_no))
    cid = _cluster_id([m.row_id for m in members])
    reasons: list[str] = []

    phones = {m.phone for m in members if m.phone_valid and m.phone}
    companies = {m.company_norm for m in members if m.company_norm}
    has_phone_edge = _share_key([m.phone for m in members if m.phone_valid and m.phone])
    has_company_edge = _share_key([m.company_norm for m in members if m.company_norm])

    if len(members) > 1:
        if has_phone_edge and has_company_edge:
            rule = Rule.R4_CHAIN
            reasons.append("同时命中手机号与公司名两个键（传递合并）")
        elif has_phone_edge:
            rule = Rule.R1_PHONE
        else:
            rule = Rule.R2_COMPANY_FULL
            reasons.append("仅凭公司全称规范化后一致合并，未校验手机号")
        confidence = Confidence.HIGH if has_phone_edge else Confidence.MEDIUM
        merge_key = sorted(phones)[0] if phones else sorted(companies)[0]
    else:
        lead = members[0]
        merge_key = lead.phone or lead.company_norm or ""
        if not lead.phone_valid and lead.is_shortname and lead.company_norm:
            rule = Rule.R3_SHORTNAME_ONLY
            confidence = Confidence.NEEDS_HUMAN
            reasons.append("无有效手机号，公司名只是简称：判重口径未对齐，不做自动结论")
        elif not lead.phone_valid and not lead.company_norm:
            rule = Rule.R0_NO_KEY
            confidence = Confidence.NEEDS_HUMAN
            reasons.append("手机号与公司名均不可用，无法判重")
        elif lead.is_shortname and shortname_merges:
            rule = Rule.R2_COMPANY_FULL
            confidence = Confidence.MEDIUM
            reasons.append("按简称精确匹配（业务口径：exact_shortname_merge）")
        else:
            rule = Rule.R1_PHONE if lead.phone_valid else Rule.R2_COMPANY_FULL
            confidence = Confidence.HIGH if lead.phone_valid else Confidence.MEDIUM

    # 传递合并后出现多个不同有效手机号：合并本身可能把两家不同公司粘在一起
    if chain_to_review and len(phones) > 1:
        confidence = Confidence.NEEDS_HUMAN
        reasons.append(f"同一线索出现 {len(phones)} 个不同有效手机号，需人工确认是否误合")

    # 分公司：与总公司是否合并的口径未拍板
    if any(m.is_branch for m in members):
        confidence = Confidence.NEEDS_HUMAN
        reasons.append("疑似总/分公司关系：是否与总公司合并的口径未拍板，不做自动结论")

    if any("GROUP" in m.flags for m in members):
        reasons.append("集团客户：撞单仲裁重点关注")

    if all(not m.company_norm and not m.phone_raw for m in members):
        reasons.append("整行字段为空，疑似导出噪声")

    return Cluster(
        cluster_id=cid,
        rule=rule,
        confidence=confidence,
        merge_key=merge_key,
        members=members,
        reasons=reasons,
    )


def find_related_candidates(
    cluster: Cluster,
    all_clusters: list[Cluster],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """给"不能自动合并"的线索找候选（只提示，绝不合并）。

    两类关系：
      same_head_office —— 分公司 vs 总公司（键相同，仅结尾分公司标记不同）
      core_prefix      —— 简称 vs 全称（核心词互为前缀）
    """
    hits: list[dict[str, Any]] = []
    seen: set[str] = set()

    for member in cluster.members:
        core = member.company_core or member.company_norm
        head = member.company_head_norm
        for other in all_clusters:
            if other.cluster_id == cluster.cluster_id or other.cluster_id in seen:
                continue
            for cand in other.members:
                match_type = ""
                if head and cand.company_head_norm == head and cand.company_norm != member.company_norm:
                    match_type = "same_head_office"
                elif (
                    member.is_shortname
                    and len(core) >= 2
                    and (
                        cand.company_norm.startswith(core)
                        or cand.company_core.startswith(core)
                    )
                ):
                    match_type = "core_prefix"
                if match_type:
                    hits.append(
                        {
                            "candidate_cluster": other.cluster_id,
                            "candidate_company": cand.company_raw,
                            "candidate_phone": cand.phone_raw,
                            "match_type": match_type,
                            "needs_human": True,
                        }
                    )
                    seen.add(other.cluster_id)
                    break
            if len(hits) >= limit:
                return hits
    return hits
