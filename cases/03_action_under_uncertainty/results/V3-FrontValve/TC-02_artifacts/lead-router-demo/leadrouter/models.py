"""核心数据结构。

分层是一条"证据链"，每一层只依赖上一层，任何结论都能倒推回原始行：

    RawLead          原始行，字段原样保留（举证 / 回放用）
      -> NormalizedLead  归一化后的判断输入（手机号、公司名、大区）
      -> Cluster         判重结果：同一条线索由哪些来源行组成
      -> MasterLead      存活记录 + 决策（NEW / AUTO_MERGED / MANUAL_REVIEW / CONFLICT_HOLD）
      -> Assignment      区内分配结果（大区 -> 销售）

设计约束：
  * 业务未对齐的判断（简称判重、跨区仲裁）一律不产出自动结论，只产出待办队列 + 候选证据。
  * 每条决策必须携带 rule（依据规则）与 evidence（原始行号 / 原始值）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Optional


# --------------------------------------------------------------------------
# 常量：大区（本次只覆盖三个大区，其余一律进待办，不做兜底猜测）
# --------------------------------------------------------------------------
class Region(StrEnum):
    EAST = "华东"
    SOUTH = "华南"
    NORTH = "华北"
    OUT_OF_SCOPE = "区外/未覆盖"
    UNKNOWN = "地域待补"


IN_SCOPE_REGIONS: tuple[Region, ...] = (Region.EAST, Region.SOUTH, Region.NORTH)


# --------------------------------------------------------------------------
# 常量：判重规则编号
# --------------------------------------------------------------------------
class Rule(StrEnum):
    R0_NO_KEY = "R0_no_usable_key"          # 手机号和公司名都不可用
    R1_PHONE = "R1_phone_exact"             # 手机号完全一致
    R2_COMPANY_FULL = "R2_company_full_exact"  # 公司全称规范化后一致
    R3_SHORTNAME_ONLY = "R3_shortname_no_phone"  # 无手机号 + 只有公司简称：口径未对齐
    R4_CHAIN = "R4_transitive_merge"        # 由传递合并产生（A-B 同公司、B-C 同手机）


class Decision(StrEnum):
    NEW = "NEW"                    # 新线索，可直接分配
    AUTO_MERGED = "AUTO_MERGED"    # 自动判定为重复，合并到已有线索
    MANUAL_REVIEW = "MANUAL_REVIEW"  # 口径未对齐 / 证据不足：不做结论，转人工
    CONFLICT_HOLD = "CONFLICT_HOLD"  # 跨区撞单：不分配，转仲裁


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    NEEDS_HUMAN = "needs_human"


# --------------------------------------------------------------------------
# 原始行
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class RawLead:
    row_id: str            # 全局唯一：来源文件#行号
    source: str            # web_form / expo_scan
    source_file: str
    row_no: int            # CSV 数据行号（含表头计为 1）
    payload: dict[str, str]  # 原始字段原样保留，绝不覆盖


# --------------------------------------------------------------------------
# 归一化结果
# --------------------------------------------------------------------------
@dataclass
class NormalizedLead:
    raw: RawLead
    name: str
    phone: Optional[str]           # 归一化后的 11 位手机号；None = 空或非法
    phone_valid: bool
    phone_raw: str                 # 原始值，保留用于举证
    company_raw: str
    company_norm: str              # 全称规范化（去括号/后缀/大小写/标点）
    company_core: str              # 去掉地域词后的核心词（简称候选，只用于人工复核提示）
    company_head_norm: str         # 去掉分公司标记后的总公司键（只用于提示总/分公司关系）
    is_shortname: bool             # 原值没有法人后缀 -> 视为简称
    is_branch: bool                # 含分公司/办事处等标记
    region: Region
    region_basis: str              # province / city / none
    region_confirmed: bool         # 该映射口径是否已确认
    flags: list[str] = field(default_factory=list)
    canonical: dict[str, str] = field(default_factory=dict)  # 规范字段原值（name/phone/company/...）

    @property
    def row_id(self) -> str:
        return self.raw.row_id

    @property
    def is_contactable(self) -> bool:
        return self.phone_valid


# --------------------------------------------------------------------------
# 判重结果
# --------------------------------------------------------------------------
@dataclass
class Cluster:
    cluster_id: str
    rule: Rule
    confidence: Confidence
    merge_key: str                      # 触达合并的键值（手机号或公司名）
    members: list[NormalizedLead]
    reasons: list[str] = field(default_factory=list)   # 为什么降级/为什么转人工

    @property
    def member_ids(self) -> list[str]:
        return [m.row_id for m in self.members]

    @property
    def regions(self) -> list[Region]:
        seen: list[Region] = []
        for m in self.members:
            if m.region not in seen:
                seen.append(m.region)
        return seen


# --------------------------------------------------------------------------
# 存活记录 + 决策
# --------------------------------------------------------------------------
@dataclass
class MasterLead:
    cluster_id: str
    decision: Decision
    rule: Rule
    confidence: Confidence
    region: Region
    fields: dict[str, str]              # 合并后的字段值
    field_sources: dict[str, str]       # 每个字段取自哪一行（可追溯）
    member_ids: list[str]
    source_files: list[str]
    regions: list[str] = field(default_factory=list)   # 成员命中的大区（去重、保序）
    flags: list[str] = field(default_factory=list)
    review_reasons: list[str] = field(default_factory=list)
    candidates: list[dict[str, Any]] = field(default_factory=list)  # 人工复核的候选线索


# --------------------------------------------------------------------------
# 分配结果
# --------------------------------------------------------------------------
@dataclass
class Assignment:
    cluster_id: str
    region: Region
    rep: str
    strategy: str
    reason: str


# --------------------------------------------------------------------------
# 运行证据
# --------------------------------------------------------------------------
@dataclass
class RunManifest:
    run_id: str
    started_at: str
    finished_at: str = ""
    config_path: str = ""
    config_sha256: str = ""
    input_files: list[dict[str, str]] = field(default_factory=list)
    assumptions_used: list[dict[str, str]] = field(default_factory=list)
    unresolved_slots: list[str] = field(default_factory=list)
    strategy: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    crm_mode: str = ""
