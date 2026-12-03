"""判重引擎：规则表 + 并查集归并 + 决策留痕。

规则表 v0.1（为什么这么定，比定了什么更重要，都写进 reason）：

  R1  手机号相同                        -> 自动合并   0.99   强键
  R2  邮箱相同                          -> 自动合并   0.95   强键
  R3  公司名相同 + 联系人姓名相同        -> 转人工复核 0.60   同名同司可能是两个人
  R4  公司名相同 且 双方均无手机号       -> 策略插槽   0.40   业务未对齐，见 slot
  R5  公司名相同但成员分属不同大区       -> 撞单提醒    --    不合并，客户层挂冲突队列

明确不采用的规则（留痕，防止后面被重新提出来）：
  X1  仅公司名相同即合并 —— 会把"同客户多个联系人"误并成一条线索，
      销售拿到合并后的线索会丢掉实际对接人，故不采用。
  X2  仅公司简称（company_brief）相同即合并 —— 弱键噪音太大，
      "上海宏图"与"深圳宏图"可能是同一集团，也可能是同名不同公司。
      company_brief 已入库，但 v0.1 没有任何规则消费它；
      它是留给 R4 正式口径的挂点，不是被遗忘的字段。
"""

from __future__ import annotations

from collections import defaultdict

from .models import (
    RULE_VERSION,
    ConflictItem,
    DedupeDecision,
    LeadKey,
    LeadRecord,
    MergeGroup,
)


class UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {i: i for i in items}

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:  # 路径压缩
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        # 稳定的合并方向，保证重跑结果一致
        if ra > rb:
            ra, rb = rb, ra
        self.parent[rb] = ra
        return True


def _index_by_key(leads: list[LeadRecord], key_type: str) -> dict[str, list[LeadRecord]]:
    index: dict[str, list[LeadRecord]] = defaultdict(list)
    for lead in leads:
        for key in lead.keys:
            if key.key_type == key_type:
                index[key.key_value].append(lead)
    return index


def group_id_for(members: list[LeadRecord]) -> str:
    """组 ID 由成员来源行稳定推导，与入库顺序、数据库自增无关。"""
    import hashlib

    joined = ",".join(sorted(m.natural_id for m in members))
    return "G-" + hashlib.sha1(joined.encode("utf-8")).hexdigest()[:12]


def dedupe(
    leads: list[LeadRecord],
    company_name_only_policy: str,
) -> tuple[list[MergeGroup], list[DedupeDecision], list[ConflictItem]]:
    """执行判重。返回 (归并组, 决策留痕, 冲突项)。"""
    decisions: list[DedupeDecision] = []
    conflicts: list[ConflictItem] = []

    by_id = {lead.natural_id: lead for lead in leads}
    uf = UnionFind(list(by_id))

    # ---------------------------------------------------- R1 / R2 强键自动合并
    for rule_id, key_type, confidence, label in (
        ("R1", "phone_e164", 0.99, "手机号相同"),
        ("R2", "email", 0.95, "邮箱相同"),
    ):
        for value, bucket in _index_by_key(leads, key_type).items():
            if len(bucket) < 2:
                continue
            members = sorted(bucket, key=lambda m: m.natural_id)
            for other in members[1:]:
                uf.union(members[0].natural_id, other.natural_id)
            decisions.append(
                DedupeDecision(
                    rule_id=rule_id,
                    action="auto_merge",
                    confidence=confidence,
                    reason=f"{label}（{key_type}={value}），同一联系人可确认为重复线索",
                    key_type=key_type,
                    key_value=value,
                    lead_natural_ids=[m.natural_id for m in members],
                )
            )

    # ------------------------------------------------ R3 同公司 + 同联系人 → 复核
    combo_index: dict[tuple[str, str], list[LeadRecord]] = defaultdict(list)
    for lead in leads:
        if lead.clean.company_norm and lead.clean.contact_norm:
            combo_index[(lead.clean.company_norm, lead.clean.contact_norm)].append(lead)
    for (company, contact), bucket in combo_index.items():
        if len(bucket) < 2:
            continue
        if len({uf.find(b.natural_id) for b in bucket}) == 1:
            # 已经由 R1/R2 强键确认为同一条线索，不需要再让人工复核一遍
            continue
        phones = {b.clean.phone_e164 for b in bucket if b.clean.phone_e164}
        if len(phones) <= 1 and any(b.clean.phone_e164 for b in bucket):
            continue  # 已由 R1 处理
        decisions.append(
            DedupeDecision(
                rule_id="R3",
                action="review",
                confidence=0.60,
                reason=(
                    f"公司名与联系人姓名均相同（{company} / {contact}），"
                    f"但手机号不同或缺失；同一公司同姓名的两个人无法自动区分，转人工复核"
                ),
                key_type="company_contact",
                key_value=f"{company}|{contact}",
                lead_natural_ids=[b.natural_id for b in sorted(bucket, key=lambda m: m.natural_id)],
            )
        )

    # ---------------------------------- R4 同公司且双方都无强键 → 由业务插槽决定
    # 这里刻意用 company_norm 而不是 company_brief：能走到这一步的线索
    # 已经完全没有手机号了，剩下的唯一抓手就是公司名本身。
    for value, bucket in _index_by_key(leads, "company_norm").items():
        phone_less = [b for b in bucket if not b.clean.phone_e164 and not b.clean.email_norm]
        if len(phone_less) < 2:
            continue
        contact_names = {b.clean.contact_norm for b in phone_less}
        if len(contact_names) == 1 and None not in contact_names:
            # 同一公司 + 同一联系人姓名且都没有强键 —— R3 已经报过了，
            # 这条不是"分不清是哪个联系人"的问题，不重复进队列
            continue
        if len({uf.find(b.natural_id) for b in phone_less}) == 1:
            # 已由强键确认为同一条线索，无需再复核
            continue
        ids = [b.natural_id for b in sorted(phone_less, key=lambda m: m.natural_id)]
        briefs = sorted({b.clean.company_brief for b in phone_less if b.clean.company_brief})
        brief_note = f"；剥离地域前缀后为「{'、'.join(briefs)}」" if briefs else ""
        if company_name_only_policy == "auto_merge_by_brief":
            action, confidence = "auto_merge", 0.40
            reason = (
                f"公司名相同（{value}）且双方手机号、邮箱均缺失{brief_note}；"
                f"按当前插槽 dedupe.company_name_only_policy=auto_merge_by_brief 执行自动合并"
                f"（该口径为演示临时决策，业务正式拍板后需重跑）"
            )
            root = ids[0]
            for other in ids[1:]:
                uf.union(root, other)
        elif company_name_only_policy == "keep_separate":
            action, confidence = "keep_separate", 0.40
            reason = (
                f"公司名相同（{value}）但手机号、邮箱均缺失{brief_note}；"
                f"按当前插槽 keep_separate 保持独立，不做任何合并"
            )
        else:  # review_queue
            action, confidence = "review", 0.40
            reason = (
                f"公司名相同（{value}）且双方手机号、邮箱均缺失{brief_note}；"
                f"仅有公司名这一个弱信号，无法判定是「同一联系人重复提交」"
                f"还是「同一家公司的两个不同联系人」，转人工复核队列，等待业务口径"
            )
            conflicts.append(
                ConflictItem(
                    kind="company_name_only",
                    lead_natural_ids=ids,
                    severity="warn",
                    detail={
                        "company_norm": value,
                        "company_brief": briefs,
                        "missing_keys": ["phone", "email"],
                        "policy": company_name_only_policy,
                    },
                )
            )
        decisions.append(
            DedupeDecision(
                rule_id="R4",
                action=action,
                confidence=confidence,
                reason=reason,
                key_type="company_norm",
                key_value=value,
                lead_natural_ids=ids,
            )
        )

    # ------------------------------------------------------------ 组装归并组
    buckets: dict[str, list[LeadRecord]] = defaultdict(list)
    for lead in leads:
        buckets[uf.find(lead.natural_id)].append(lead)

    groups: list[MergeGroup] = []
    for members in buckets.values():
        members = sorted(members, key=lambda m: m.natural_id)
        gid = group_id_for(members)
        rule_ids = sorted(
            {
                d.rule_id
                for d in decisions
                if d.action == "auto_merge"
                and set(d.lead_natural_ids) & {m.natural_id for m in members}
            }
        )
        for member in members:
            member.group_id = gid
        groups.append(MergeGroup(group_id=gid, members=members, rule_ids=rule_ids))

    groups.sort(key=lambda g: g.group_id)

    # ---------------------------------- R5 同一公司跨大区 → 客户层撞单提醒（不合并）
    company_regions: dict[str, set[str]] = defaultdict(set)
    company_members: dict[str, list[LeadRecord]] = defaultdict(list)
    for lead in leads:
        if lead.clean.company_norm and lead.region:
            company_regions[lead.clean.company_norm].add(lead.region)
            company_members[lead.clean.company_norm].append(lead)

    for company, regions in company_regions.items():
        if len(regions) < 2:
            continue
        members = sorted(company_members[company], key=lambda m: m.natural_id)
        conflicts.append(
            ConflictItem(
                kind="same_account_multi_region",
                lead_natural_ids=[m.natural_id for m in members],
                severity="warn",
                detail={
                    "company_norm": company,
                    "regions": sorted(regions),
                    "note": "客户层提醒：同一公司被多个大区跟进。单条线索仍按各自地域分配，"
                            "但需要在客户层面确定唯一归属，否则会出现两个销售跟同一家客户。",
                },
                group_id=members[0].group_id,
            )
        )
        decisions.append(
            DedupeDecision(
                rule_id="R5",
                action="keep_separate",
                confidence=1.0,
                reason=(
                    f"同一公司（{company}）的线索分别落在 {'、'.join(sorted(regions))} 多个大区，"
                    f"判定为跨区撞单；不做自动合并，挂冲突队列等待仲裁口径"
                ),
                key_type="company_norm",
                key_value=company,
                lead_natural_ids=[m.natural_id for m in members],
            )
        )

    return groups, decisions, conflicts


__all__ = ["dedupe", "UnionFind", "group_id_for", "RULE_VERSION"]
