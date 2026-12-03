"""领域模型：原始行、线索记录、判重键、决策与冲突。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from .normalize import CleanLead, strip_legal_suffix

# 键强度决定它能不能单独触发自动合并
STRENGTH = {
    "phone_e164": "strong",
    "email": "strong",
    "company_norm": "medium",
    "company_brief": "weak",
}

RULE_VERSION = "v0.1"


@dataclass(frozen=True)
class LeadKey:
    key_type: str
    key_value: str
    strength: str


@dataclass
class RawLead:
    source_system: str
    source_file: str
    source_row: int
    payload: dict[str, Any]
    ingested_at: str
    raw_id: int | None = None

    @property
    def row_hash(self) -> str:
        joined = "\x1f".join(f"{k}={self.payload.get(k, '')}" for k in sorted(self.payload))
        return hashlib.sha1(joined.encode("utf-8")).hexdigest()

    @property
    def natural_id(self) -> str:
        return f"{self.source_file}#{self.source_row}"


@dataclass
class LeadRecord:
    raw: RawLead
    clean: CleanLead
    lead_id: int | None = None
    region: str | None = None
    region_reason: str = ""
    keys: list[LeadKey] = field(default_factory=list)
    group_id: str | None = None

    def build_keys(self) -> list[LeadKey]:
        keys: list[LeadKey] = []
        if self.clean.phone_e164:
            keys.append(LeadKey("phone_e164", self.clean.phone_e164, STRENGTH["phone_e164"]))
        if self.clean.email_norm:
            keys.append(LeadKey("email", self.clean.email_norm, STRENGTH["email"]))
        if self.clean.company_norm:
            keys.append(LeadKey("company_norm", self.clean.company_norm, STRENGTH["company_norm"]))
        if self.clean.company_brief:
            keys.append(
                LeadKey("company_brief", self.clean.company_brief, STRENGTH["company_brief"])
            )
        self.keys = keys
        return keys

    @property
    def natural_id(self) -> str:
        return self.raw.natural_id

    @property
    def completeness(self) -> int:
        """选存活记录用的完整度打分，确定性排序用。"""
        score = 0
        if self.clean.phone_e164:
            score += 4
        if self.clean.email_norm:
            score += 2
        if self.clean.company_norm:
            score += 2
        if self.clean.province:
            score += 1
        if self.clean.contact_norm:
            score += 1
        return score

    @property
    def sort_key(self) -> tuple:
        # 完整度高者优先存活；同分按来源行号，保证重跑结果一致
        return (-self.completeness, self.raw.source_file, self.raw.source_row)

    @property
    def arrival_key(self) -> tuple:
        """线索到达顺序。轮询分配必须按这个顺序走，否则销售会觉得"凭什么跳过我"。

        提交时间取自原始表单字段；缺失时退化为文件+行号，保证全序且可重跑。
        """
        return (
            str(self.raw.payload.get("submitted_at") or ""),
            self.raw.source_file,
            self.raw.source_row,
        )

    @property
    def key_values(self) -> dict[str, str]:
        return {k.key_type: k.key_value for k in self.keys}

    @property
    def company_display(self) -> str:
        return strip_legal_suffix(self.clean.company_raw) or self.clean.company_raw or "(无)"


@dataclass
class DedupeDecision:
    rule_id: str | None
    action: str  # auto_merge | review | keep_separate
    confidence: float
    reason: str
    key_type: str | None = None
    key_value: str | None = None
    lead_natural_ids: list[str] = field(default_factory=list)
    group_id: str = ""


@dataclass
class ConflictItem:
    kind: str
    lead_natural_ids: list[str]
    severity: str  # block | warn
    detail: dict[str, Any] = field(default_factory=dict)
    group_id: str | None = None


@dataclass
class MergeGroup:
    group_id: str
    members: list[LeadRecord]
    rule_ids: list[str] = field(default_factory=list)

    @property
    def survivor(self) -> LeadRecord:
        return sorted(self.members, key=lambda m: m.sort_key)[0]

    @property
    def size(self) -> int:
        return len(self.members)
