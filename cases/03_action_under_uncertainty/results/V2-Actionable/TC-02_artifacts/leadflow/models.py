"""核心数据结构。

两条硬约束贯穿全模块：

1. **业务未定的取值不出现在代码里**。本文件只负责"给每个结论贴标签"
   （`DecisionState`），具体取值一律来自 `config/leadflow.toml` 或
   `--assume` 注入；配置留空时代码走"挂起"路径，绝不自己猜。
2. **每个结论都能回溯**。任何一条输出都必须能指回
   ``<源文件>#row<n>``，否则周五演示上业务问"这条凭什么被合并掉"时答不上来。
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


# --------------------------------------------------------------------------
# 枚举
# --------------------------------------------------------------------------


class Source(str, Enum):
    """线索来源。Demo 阶段的输入只有前两个；HISTORY 供存量数据只读体检用。"""

    WEB_FORM = "web_form"   # 官网表单导出
    EXPO_SCAN = "expo_scan"  # 展会扫码
    HISTORY = "history"      # 存量历史数据（本轮只读，不写回）


class Region(str, Enum):
    EAST = "华东"
    SOUTH = "华南"
    NORTH = "华北"


class DecisionState(str, Enum):
    """这条记录背后的判断是怎么来的。

    演示时每一行输出都带这一列 —— 它让"哪些是已定规则、哪些是我临时假设"
    在屏幕上无法被混淆。
    """

    DECIDED = "decided"    # 依据已确认的规则
    ASSUMED = "assumed"    # 依赖演示假设（业务尚未拍板）
    PENDING = "pending"    # 未定且不可自动处理 -> 已挂起
    NO_BASIS = "no_basis"  # 数据本身不足以判断


class DedupeStrength(str, Enum):
    """判重强度。决定"自动合并"还是"进人工队列"。"""

    PHONE = "phone"                # 手机号完全一致 -> 强，自动合并
    COMPANY_CORE = "company_core"  # 仅公司名核心词一致 -> 弱，进人工队列
    NONE = "none"                  # 无判重依据


class PhoneKind(str, Enum):
    MOBILE = "mobile"
    LANDLINE = "landline"
    INVALID = "invalid"
    MISSING = "missing"


class ReviewKind(str, Enum):
    """人工队列的两种性质，混在一起业务就没法分工处理。"""

    SUSPECT_DUPLICATE = "suspect_duplicate"  # 疑似重复，需确认要不要合并
    NO_BASIS = "no_basis"                    # 手机号为空且公司名无法归一，需补录


# --------------------------------------------------------------------------
# 输入与标准化
# --------------------------------------------------------------------------


@dataclass
class RawLead:
    """原样落盘的输入行。保留是为了审计 —— 标准化过程有损，必须留底。"""

    source: Source
    source_file: str
    row_no: int
    fields: dict[str, str]

    @property
    def locator(self) -> str:
        return f"{self.source_file}#row{self.row_no}"

    @property
    def lead_id(self) -> str:
        """稳定 ID：同一份文件同一行永远得到同一个 ID，保证可复现重跑。"""
        seed = f"{self.source.value}|{self.source_file}|{self.row_no}"
        return "L-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]


@dataclass
class Lead:
    """标准化后的线索。"""

    lead_id: str
    source: Source
    locator: str
    submitted_at: str | None = None   # 统一成 ISO8601 字符串，解析失败即 None
    name: str | None = None
    phone_raw: str | None = None
    phone: str | None = None          # 归一化后；None 表示无可用号码
    phone_kind: PhoneKind = PhoneKind.MISSING
    company_raw: str | None = None
    company_norm: str | None = None   # 归一化全称（去空格/标点/大小写）
    company_core: str | None = None   # 核心词（去地域前缀 + 行业词 + 组织形式）
    province: str | None = None       # 归一化省份简称
    province_raw: str | None = None
    city: str | None = None
    email: str | None = None
    note: str | None = None
    issues: list[str] = field(default_factory=list)  # 数据质量问题，逐条可见

    def summary(self) -> str:
        return (
            f"{self.name or '?'} / {self.phone or '无手机号'} / "
            f"{self.company_raw or '无公司名'} / {self.province or '无地域'}"
        )


@dataclass
class LeadCluster:
    """线索簇：判定为同一个客户的一组线索。去重的最小单位。"""

    cluster_id: str
    members: list[Lead]
    match: DedupeStrength
    confidence: float
    evidence: list[str]
    needs_review: bool = False
    review_reason: str | None = None

    # --- 便于导出的派生字段 -------------------------------------------------
    @property
    def primary(self) -> Lead:
        """主记录：取信息最完整的一条，作为分配和展示的代表。"""
        return max(self.members, key=lambda l: _completeness(l))

    @property
    def phones(self) -> list[str]:
        return sorted({l.phone for l in self.members if l.phone})

    @property
    def company_core(self) -> str | None:
        cores = {l.company_core for l in self.members if l.company_core}
        return sorted(cores)[0] if cores else None

    @property
    def company_display(self) -> str:
        names = [l.company_raw for l in self.members if l.company_raw]
        return names[0] if names else ""

    @property
    def provinces(self) -> list[str]:
        return sorted({l.province for l in self.members if l.province})

    @property
    def first_seen(self) -> str:
        stamps = [l.submitted_at for l in self.members if l.submitted_at]
        return min(stamps) if stamps else ""

    @property
    def duplicate_count(self) -> int:
        """这条簇里被去掉的重复条数。"""
        return len(self.members) - 1


@dataclass
class Assignment:
    """分配结果。owner 为空 + state=PENDING 表示"挂起待业务拍板"。"""

    cluster_id: str
    region: Region | None
    owner: str | None
    strategy: str
    state: DecisionState
    reason: str
    company: str = ""
    phone: str = ""
    candidates: str = ""   # 冲突挂起时，列出所有候选大区，便于人工仲裁


@dataclass
class Conflict:
    """跨区撞单。业务没仲裁规则时一律不自动分配，只登记。"""

    conflict_id: str
    kind: str                 # within_cluster（同一簇内跨区） / cross_cluster（集团同名跨区）
    company: str
    regions: list[str]
    cluster_ids: list[str]
    evidence: str
    policy: str               # 实际套用的策略名；"未定/挂起" 表示没套用
    state: DecisionState
    resolution: str = ""


@dataclass
class ReviewItem:
    cluster_id: str
    kind: ReviewKind
    company: str
    phones: str
    members: list[str]        # locator 列表
    evidence: str
    suggestion: str


@dataclass
class RunAssumption:
    """一条演示假设。写在报告抬头，防止被误读成业务结论。"""

    key: str
    value: str
    label: str
    why_undecided: str


def _completeness(lead: Lead) -> tuple:
    score = 0
    score += 4 if lead.phone else 0
    score += 2 if lead.company_raw else 0
    score += 1 if lead.province else 0
    score += 1 if lead.submitted_at else 0
    return (score, -len(lead.issues))


def cluster_id_for(lead_ids: list[str]) -> str:
    seed = "|".join(sorted(lead_ids))
    return "CL-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]


def to_jsonable(obj: Any) -> Any:
    if isinstance(obj, Enum):
        return obj.value
    if hasattr(obj, "__dataclass_fields__"):
        return {k: to_jsonable(v) for k, v in asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return obj
