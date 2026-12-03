"""配置装载：机制固定在代码，取值全部外置。

设计原则（对应"机制与配置分开"）：
- **已定的值**（三个大区名、两个线索来源、判重维度）写进 ``config/leadflow.toml``；
- **未定的项**留空字符串，并在 ``SLOTS`` 里登记它的"未定时代码怎么走"。
  代码遇到空值不会补默认值，只会走挂起路径。
- ``--assume key=value`` 可以在演示时临时注入取值，注入结果会带进运行报告，
  每条受影响的记录标 ``assumed``，不会伪装成已定规则。
"""

from __future__ import annotations

import csv
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from .models import Region

CONFIG_PATH = Path("config/leadflow.toml")


# --------------------------------------------------------------------------
# 已定值：来源与字段别名
# --------------------------------------------------------------------------

@dataclass
class SourceSpec:
    key: str
    label: str
    encoding: str                    # "" = 自动嗅探
    columns: dict[str, list[str]]    # 标准字段 -> 候选表头别名
    required: tuple[str, ...]


@dataclass
class Settings:
    sources: dict[str, SourceSpec]
    decisions: dict[str, str | None]
    region_map_path: Path
    city_map_path: Path
    roster_path: Path | None
    crm_field_map: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------------
# 未定项登记表。这份表驱动三处：配置留空的默认值、运行报告、DECISIONS.md
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Slot:
    key: str
    label: str
    options: tuple[str, ...]
    undecided_behavior: str   # 配置留空时代码的实际行为
    why_undecided: str
    owner: str                # 谁拍板（未确认则写"待指派"）
    affects: str              # 影响哪段流程


SLOTS: tuple[Slot, ...] = (
    Slot(
        key="intra_region_strategy",
        label="区内销售怎么分",
        options=("round_robin", "load_balance"),
        undecided_behavior="不分配，整批挂起为 pending，输出候选池供人工领单",
        why_undecided="大区经理未拍板：轮询保公平 vs 按在手负载保效率",
        owner="大区经理（三位）",
        affects="阶段 4 分配 / assignments.csv 的 owner 列",
    ),
    Slot(
        key="cross_region_policy",
        label="跨区撞单怎么仲裁",
        options=("manual_queue", "first_touch", "hq_region"),
        undecided_behavior="不仲裁，登记进 conflicts.csv 并挂起，主表两区都不写 owner",
        why_undecided="业务在吵；涉及业绩归属，属不可自动化决策",
        owner="销售负责人",
        affects="阶段 5 仲裁 / conflicts.csv",
    ),
    Slot(
        key="weak_dedupe_policy",
        label="仅公司名一致的弱判重怎么处理",
        options=("review_queue", "auto_merge", "ignore"),
        undecided_behavior="……本项兜底即 review_queue（进人工队列），非业务已决项，"
                           "业务对齐后可改 auto_merge 或 ignore",
        why_undecided="手机号为空、只留公司简称时的判重口径未对齐",
        owner="销售运营",
        affects="阶段 3 判重 / review_queue.csv",
    ),
    Slot(
        key="history_cleanup",
        label="存量 3 万条历史脏数据是否清洗",
        options=("off", "report_only", "apply"),
        undecided_behavior="本轮不碰存量，只允许 report_only 只读体检",
        why_undecided="清洗会改动唯一事实源，属不可逆动作，需要先看到规模再定",
        owner="销售运营 + 数据",
        affects="history-scan 子命令，不影响 Demo 主链路",
    ),
    Slot(
        key="province_region_map",
        label="省份归属哪个大区",
        options=("业务确认版", "候选版(我整理)"),
        undecided_behavior="候选表按行标注争议项；未收录省份进 unroutable.csv",
        why_undecided="山东/福建/江西等归属本身有争议，且无华中华北大区承接河南湖北湖南等",
        owner="销售负责人",
        affects="阶段 2 分派大区，是本链路唯一必须在演示前拿到最小共识的项",
    ),
)


def slot_by_key(key: str) -> Slot | None:
    for slot in SLOTS:
        if slot.key == key:
            return slot
    return None


# --------------------------------------------------------------------------
# 装载
# --------------------------------------------------------------------------

_BUILTIN_SOURCE_DEFAULTS = {
    # 表头别名只是"候选"，不是业务口径。周五上午用
    #   python -m leadflow inspect <file>
    # 打出真实表头后，按下表补齐/改写即可，代码不用动。
    "web_form": SourceSpec(
        key="web_form",
        label="官网表单导出",
        encoding="",
        columns={
            "submitted_at": ["提交时间", "创建时间", "时间", "提交日期", "线索时间"],
            "name": ["姓名", "联系人", "客户姓名", "称呼"],
            "phone": ["手机号", "手机", "联系电话", "电话", "联系方式", "手机号码"],
            "company": ["公司名称", "公司", "单位", "企业名称", "公司全称", "单位名称"],
            "province": ["省份", "所在省份", "省", "省市", "所在地区", "地区"],
            "city": ["城市", "所在城市", "市", "所在地"],
            "email": ["邮箱", "电子邮箱", "email", "邮件"],
            "note": ["备注", "留言", "需求", "说明"],
        },
        required=("phone",),
    ),
    "expo_scan": SourceSpec(
        key="expo_scan",
        label="展会扫码",
        encoding="",
        columns={
            "submitted_at": ["扫码时间", "扫描时间", "时间", "日期"],
            "name": ["联系人", "姓名", "客户姓名"],
            "phone": ["电话", "手机号", "手机", "联系电话", "联系方式", "号码"],
            "company": ["单位", "公司", "单位名称", "公司名称", "企业"],
            "province": ["所在地区", "地区", "省份", "省市", "城市"],
            "city": ["城市", "所在城市", "市"],
            "email": ["邮箱", "email", "电子邮箱"],
            "note": ["备注", "兴趣点", "意向", "说明"],
        },
        required=("phone",),
    ),
}


def load_settings(config_path: Path | str = CONFIG_PATH) -> Settings:
    path = Path(config_path)
    raw: dict = {}
    if path.exists():
        with path.open("rb") as fh:
            raw = tomllib.load(fh)

    sources: dict[str, SourceSpec] = {}
    for key, spec in _BUILTIN_SOURCE_DEFAULTS.items():
        overrides = raw.get("sources", {}).get(key, {})
        columns = dict(spec.columns)
        columns.update({k: list(v) for k, v in overrides.get("columns", {}).items()})
        sources[key] = replace(
            spec,
            encoding=overrides.get("encoding", spec.encoding),
            columns=columns,
            required=tuple(overrides.get("required", spec.required)),
        )

    decisions = {slot.key: None for slot in SLOTS}
    for key, value in raw.get("decisions", {}).items():
        decisions[key] = (value or None) if isinstance(value, str) else value

    paths = raw.get("paths", {})
    return Settings(
        sources=sources,
        decisions=decisions,
        region_map_path=Path(paths.get("region_map", "config/region_map.candidate.csv")),
        city_map_path=Path(paths.get("city_map", "config/city_province.candidate.csv")),
        roster_path=Path(paths["roster"]) if paths.get("roster") else None,
        crm_field_map=dict(raw.get("crm", {}).get("field_map", {})),
    )


def apply_assumptions(settings: Settings, pairs: list[str]) -> tuple[Settings, list[str]]:
    """把 ``--assume key=value`` 注入 decisions。返回 (新配置, 警告列表)。"""
    decisions = dict(settings.decisions)
    warnings: list[str] = []
    for pair in pairs:
        if "=" not in pair:
            warnings.append(f"--assume 参数格式应为 key=value，已忽略：{pair}")
            continue
        key, value = pair.split("=", 1)
        key, value = key.strip(), value.strip()
        slot = slot_by_key(key)
        if slot is None:
            warnings.append(f"--assume 的键不在未定项登记表里，已忽略：{key}")
            continue
        if value not in slot.options:
            warnings.append(
                f"--assume {key}={value} 不在候选项 {slot.options} 内，已忽略"
            )
            continue
        decisions[key] = value
    return replace(settings, decisions=decisions), warnings


# --------------------------------------------------------------------------
# 地域映射表（数据文件，不是代码）
# --------------------------------------------------------------------------

@dataclass
class RegionMap:
    """省份/城市 -> 大区。``disputed`` 记下业务口径有争议的行，报告里要单独提示。"""

    province_to_region: dict[str, str]
    city_to_region: dict[str, str]
    city_to_province: dict[str, str]
    disputed: dict[str, str]

    def region_of(self, province: str | None, city: str | None) -> tuple[str | None, str]:
        """返回 (大区, 判定说明)。找不到时大区为 None。"""
        if province and province in self.province_to_region:
            note = "省份直查"
            if province in self.disputed:
                note = f"省份直查（争议：{self.disputed[province]}）"
            return self.province_to_region[province], note
        if province and province in self.city_to_region:
            return self.city_to_region[province], "地域列填的是城市"
        if city and city in self.city_to_region:
            region = self.city_to_region[city]
            via = self.city_to_province.get(city, "")
            return region, f"城市转省份({via})"
        return None, "未收录"


def load_region_map(province_path: Path | str, city_path: Path | str | None = None) -> RegionMap:
    province_to_region: dict[str, str] = {}
    disputed: dict[str, str] = {}
    p = Path(province_path)
    if p.exists():
        with p.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                prov = (row.get("省份") or "").strip()
                region = (row.get("大区") or "").strip()
                note = (row.get("备注") or "").strip()
                if not prov:
                    continue
                if region:
                    province_to_region[prov] = region
                if note:
                    disputed[prov] = note

    city_to_province: dict[str, str] = {}
    city_to_region: dict[str, str] = {}
    c = Path(city_path) if city_path else None
    if c and c.exists():
        with c.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                city = (row.get("城市") or "").strip()
                prov = (row.get("省份") or "").strip()
                if not city or not prov:
                    continue
                city_to_province[city] = prov
                if prov in province_to_region:
                    city_to_region[city] = province_to_region[prov]

    return RegionMap(province_to_region, city_to_region, city_to_province, disputed)


def load_roster(path: Path | str) -> list[dict]:
    """销售名册：大区 / 销售 / 当前在手线索数。

    ``当前在手线索数`` 只有"按负载分"才用得到；轮询时忽略。
    这份数据 Demo 用示例值，真实值需销售运营提供 —— 见 DECISIONS.md。
    """
    rows: list[dict] = []
    p = Path(path)
    if not p.exists():
        return rows
    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            region = (row.get("大区") or "").strip()
            name = (row.get("销售") or "").strip()
            if not region or not name:
                continue
            try:
                load = int(float((row.get("当前在手线索数") or "0").strip() or 0))
            except ValueError:
                load = 0
            rows.append({"region": region, "name": name, "load": load})
    return rows


def regions_from_config() -> tuple[str, ...]:
    return tuple(r.value for r in Region)
