"""配置加载与插槽解析。

机制与配置分离：本文件只负责"怎么读、怎么校验、插槽怎么解析"，
所有具体值都在 config/pipeline.json。

未定项在配置里是显式 null，不补任何默认值。运行时若某个
required_for_run 的插槽仍为空，直接抛 MissingSlot 并列出全部缺口，
绝不用隐含默认值把流程带过去——这样"没拍板"这件事在 Demo 上是
可见的，而不是藏在某一行代码里。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class MissingSlot(RuntimeError):
    """必填插槽未定，且没有在本次运行中显式覆盖。"""


class UnknownSlot(KeyError):
    """--set 传了配置里不存在的插槽名。"""


class InvalidSlotValue(ValueError):
    """插槽取值不在允许的选项内。"""


@dataclass
class Slot:
    key: str
    value: Any
    options: list[str]
    required_for_run: bool
    owner: str
    question: str
    source: str = "config"  # config | override

    @property
    def decided(self) -> bool:
        return self.value is not None

    @property
    def source_label(self) -> str:
        if self.source == "override":
            return "本次运行显式覆盖（演示临时决策，待正式拍板）"
        return "配置已确认"


@dataclass
class Config:
    raw: dict
    overrides: dict
    slots: dict[str, Slot] = field(default_factory=dict)

    # ---------------------------------------------------------------- 取值
    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def slot(self, key: str) -> Slot:
        if key not in self.slots:
            raise UnknownSlot(key)
        return self.slots[key]

    # ------------------------------------------------------------ 校验入口
    def assert_ready(self) -> None:
        """必填插槽全部有值才允许继续跑。"""
        missing = [
            s for s in self.slots.values() if s.required_for_run and not s.decided
        ]
        if missing:
            lines = ["以下插槽尚未拍板，且本次运行未显式覆盖："]
            for s in missing:
                lines.append(
                    f"  - {s.key}\n"
                    f"      待定问题：{s.question}\n"
                    f"      决策人  ：{s.owner}\n"
                    f"      可选值  ：{', '.join(s.options)}\n"
                    f"      本次跑法：--set {s.key}=<选项>"
                )
            lines.append(
                "\n不补默认值是有意的：这类口径会直接改变分配结果，"
                "用默认值跑出来的结果不能拿去和业务对账。"
            )
            raise MissingSlot("\n".join(lines))

    # ------------------------------------------------------------ 辅助视图
    @property
    def owner_pools(self) -> dict[str, list[str]]:
        pools: dict[str, list[str]] = {}
        for region, spec in (self.get("regions") or {}).items():
            if region.startswith("_"):
                continue
            pools[region] = list(spec.get("owners") or [])
        return pools

    @property
    def province_to_region(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for region, spec in (self.get("regions") or {}).items():
            if region.startswith("_"):
                continue
            for prov in spec.get("provinces") or []:
                mapping[prov] = region
        return mapping

    def region_draft_flags(self) -> list[str]:
        """列出本次运行依赖的、尚未业务确认的草稿值。"""
        flags: list[str] = []
        regions = self.get("regions") or {}
        if str(regions.get("_status", "")).startswith("draft"):
            flags.append("省级行政区 -> 大区映射为草稿，路由结果需业务确认")
        for region, spec in regions.items():
            if region.startswith("_"):
                continue
            if str(spec.get("owners_status", "")).startswith("draft"):
                flags.append(f"{region} 销售名单为占位，非真实花名册")
        if not flags:
            flags.append("无")
        # 去重保序
        seen: set[str] = set()
        return [f for f in flags if not (f in seen or seen.add(f))]


def load(path: str | Path, overrides: dict[str, str] | None = None) -> Config:
    """读取配置并解析插槽。overrides 来自命令行 --set key=value。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    pending = dict(overrides or {})

    slots: dict[str, Slot] = {}
    for key, spec in (raw.get("slots_pending_decision") or {}).items():
        options = list(spec.get("options") or [])
        if key in pending:
            value, source = pending.pop(key), "override"
        else:
            value, source = spec.get("value"), "config"

        if value is not None and options and value not in options:
            raise InvalidSlotValue(
                f"插槽 {key} 取值 {value!r} 不在允许选项 {options} 内"
            )
        slots[key] = Slot(
            key=key,
            value=value,
            options=options,
            required_for_run=bool(spec.get("required_for_run")),
            owner=str(spec.get("owner") or ""),
            question=str(spec.get("question") or ""),
            source=source,
        )

    if pending:
        raise UnknownSlot(
            f"--set 指定了配置中不存在的插槽：{sorted(pending)}；"
            f"可用插槽：{sorted(slots)}"
        )
    return Config(raw=raw, overrides=dict(overrides or {}), slots=slots)
