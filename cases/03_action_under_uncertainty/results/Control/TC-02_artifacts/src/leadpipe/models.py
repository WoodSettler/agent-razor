"""leadpipe 核心数据结构。

约定（重要）：所有跨阶段传递的数据只有本文件里的类型，阶段之间不允许传裸 dict。
这样做的目的：CRM 写入接口、判重规则、分配策略这三件还没定的事，都只影响
"某个阶段的实现"，不会让上下游跟着改。

数据流：
    RawRow ──normalize──> Lead ──dedupe──> LeadCluster ──region/arbitrate──> Assignment
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Iterable, Mapping


def digest(*parts: str, size: int = 10) -> str:
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:size]


# --------------------------------------------------------------------------- #
# 枚举：所有"状态"必须显式，禁止用 None 表达多种含义
# --------------------------------------------------------------------------- #
class SourceKind(str, Enum):
    WEBSITE_FORM = "website_form"
    EXPO_SCAN = "expo_scan"

    @property
    def label(self) -> str:
        return {"website_form": "官网表单导出", "expo_scan": "展会扫码"}[self.value]


class Region(str, Enum):
    EAST = "华东"
    SOUTH = "华南"
    NORTH = "华北"


class LeadFlag(str, Enum):
    """线索级质量问题。只标注、不丢数据。"""

    MISSING_PHONE = "missing_phone"
    INVALID_PHONE = "invalid_phone"          # 有值但不可用（如 Excel 科学计数法）
    NON_MOBILE_PHONE = "non_mobile_phone"    # 座机/分机，不参与手机号判重
    MISSING_COMPANY = "missing_company"
    NO_REGION_HINT = "no_region_hint"
    UNKNOWN_REGION = "unknown_region"        # 有省份值但映射不到三大区
    ROW_UNPARSABLE = "row_unparsable"


class MatchMethod(str, Enum):
    PHONE_EXACT = "phone_exact"
    COMPANY_NORM_EXACT = "company_norm_exact"
    COMPANY_FUZZY = "company_fuzzy"


class ClusterStatus(str, Enum):
    SINGLETON = "singleton"
    AUTO_MERGED = "auto_merged"
    NEEDS_REVIEW = "needs_review"            # 疑似同一家但规则未拍板，不自动合并


class AssignmentStatus(str, Enum):
    ASSIGNED = "assigned"
    PENDING_REVIEW = "pending_review"        # 归属待人工确认（判重未定或同区域一家多号）
    CROSS_REGION_CONFLICT = "cross_region_conflict"   # 跨区撞单，进入仲裁队列
    NO_REGION = "no_region"                  # 地域无法识别
    NO_OWNER = "no_owner"                    # 大区内无可用销售


class ConflictReason(str, Enum):
    MULTI_REGION_IN_CLUSTER = "multi_region_in_cluster"
    SAME_COMPANY_DIFF_PHONE_CROSS_REGION = "same_company_diff_phone_cross_region"
    SAME_COMPANY_DIFF_PHONE_SAME_REGION = "same_company_diff_phone_same_region"


# --------------------------------------------------------------------------- #
# 采集层
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class RawRow:
    """原始一行，一字不改地留着，用于事后对账。"""

    source: SourceKind
    line_no: int
    payload: Mapping[str, str]

    def field(self, column: str | None) -> str:
        if not column:
            return ""
        return (self.payload.get(column) or "").strip()


@dataclass
class Lead:
    """归一化后的单条线索。phone_canonical / company_canonical 为空表示"不能作为判重键"。"""

    lead_id: str
    source: SourceKind
    line_no: int
    raw: RawRow
    phone_raw: str = ""
    phone_canonical: str | None = None
    company_raw: str = ""
    company_canonical: str | None = None
    contact_name: str = ""
    email: str = ""
    province_raw: str = ""
    city_raw: str = ""
    campaign: str = ""
    created_at: datetime | None = None
    region_hint: Region | None = None
    flags: set[LeadFlag] = field(default_factory=set)

    @staticmethod
    def make_id(source: SourceKind, line_no: int, payload: Mapping[str, str]) -> str:
        body = "|".join(f"{k}={payload[k]}" for k in sorted(payload))
        return f"L-{digest(source.value, str(line_no), body)}"

    @property
    def has_phone(self) -> bool:
        return bool(self.phone_canonical)

    @property
    def has_company(self) -> bool:
        return bool(self.company_canonical)

    @property
    def usable_keys(self) -> tuple[str, ...]:
        keys = []
        if self.has_phone:
            keys.append(f"phone:{self.phone_canonical}")
        if self.has_company:
            keys.append(f"company:{self.company_canonical}")
        return tuple(keys)

    @property
    def created_at_iso(self) -> str:
        return self.created_at.isoformat(sep=" ") if self.created_at else ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "lead_id": self.lead_id,
            "source": self.source.value,
            "line_no": self.line_no,
            "phone_raw": self.phone_raw,
            "phone_canonical": self.phone_canonical or "",
            "company_raw": self.company_raw,
            "company_canonical": self.company_canonical or "",
            "contact_name": self.contact_name,
            "email": self.email,
            "province_raw": self.province_raw,
            "city_raw": self.city_raw,
            "campaign": self.campaign,
            "created_at": self.created_at_iso,
            "region_hint": self.region_hint.value if self.region_hint else "",
            "flags": sorted(f.value for f in self.flags),
        }


# --------------------------------------------------------------------------- #
# 判重层
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MatchEvidence:
    """判重证据。任何自动合并都必须能被这一条解释清楚。"""

    left_id: str
    right_id: str
    method: MatchMethod
    key_value: str
    confidence: float
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_id": self.left_id,
            "right_id": self.right_id,
            "method": self.method.value,
            "key_value": self.key_value,
            "confidence": round(self.confidence, 4),
            "note": self.note,
        }


@dataclass
class LeadCluster:
    """去重后的线索实体，是分配与 CRM 写入的最小单位。"""

    cluster_id: str
    lead_ids: list[str]
    status: ClusterStatus
    matched_by: set[MatchMethod] = field(default_factory=set)
    confidence: float = 1.0
    evidence: list[MatchEvidence] = field(default_factory=list)
    region: Region | None = None
    region_candidates: set[Region] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)

    @staticmethod
    def make_id(lead_ids: Iterable[str]) -> str:
        return f"C-{digest(*sorted(lead_ids), size=12)}"

    @property
    def size(self) -> int:
        return len(self.lead_ids)


@dataclass
class CompanyConflict:
    """同名不同号：可能是集团多联系人，也可能是脏数据。一律不自动合并。"""

    company_canonical: str
    cluster_ids: list[str]
    reason: ConflictReason


# --------------------------------------------------------------------------- #
# 分配层
# --------------------------------------------------------------------------- #
@dataclass
class Assignment:
    cluster_id: str
    region: Region | None
    owner: str | None
    status: AssignmentStatus
    strategy: str = ""
    decided_by: str = ""      # "policy" 或 "demo_assumption:<slot>"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "region": self.region.value if self.region else "",
            "owner": self.owner or "",
            "status": self.status.value,
            "strategy": self.strategy,
            "decided_by": self.decided_by,
            "notes": " / ".join(self.notes),
        }


@dataclass
class ArbitrationCase:
    case_id: str
    reason: ConflictReason
    cluster_ids: list[str]
    regions: list[Region]
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "reason": self.reason.value,
            "cluster_ids": "|".join(self.cluster_ids),
            "regions": "|".join(r.value for r in self.regions),
            "detail": self.detail,
        }


# --------------------------------------------------------------------------- #
# 运行产物：一次 run 的全部可审计信息
# --------------------------------------------------------------------------- #
@dataclass
class RunResult:
    run_id: str
    generated_at: str
    leads: list[Lead] = field(default_factory=list)
    clusters: list[LeadCluster] = field(default_factory=list)
    assignments: list[Assignment] = field(default_factory=list)
    cases: list[ArbitrationCase] = field(default_factory=list)
    ingest_stats: dict[str, dict[str, Any]] = field(default_factory=dict)
    dedupe_stats: dict[str, int] = field(default_factory=dict)
    decisions: dict[str, str] = field(default_factory=dict)
    decision_sources: dict[str, str] = field(default_factory=dict)
    assumptions_applied: list[dict[str, str]] = field(default_factory=list)
    state_before: dict[str, Any] = field(default_factory=dict)
    state_after: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    output_dir: str = ""

    def add_event(self, stage: str, message: str, **fields: Any) -> None:
        self.events.append({"stage": stage, "message": message, **fields})

    @property
    def leads_by_id(self) -> dict[str, Lead]:
        return {lead.lead_id: lead for lead in self.leads}

    @property
    def clusters_by_id(self) -> dict[str, LeadCluster]:
        return {cluster.cluster_id: cluster for cluster in self.clusters}

    @property
    def assignments_by_status(self) -> dict[str, list[Assignment]]:
        out: dict[str, list[Assignment]] = {}
        for item in self.assignments:
            out.setdefault(item.status.value, []).append(item)
        return out
