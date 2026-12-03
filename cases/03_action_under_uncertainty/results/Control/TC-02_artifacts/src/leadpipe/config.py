"""配置加载 + 未决项槽位（decision slots）。

设计要点（对应"机制与配置分离、未指定项不补默认值"）：
- 已确定的值 → config/pipeline.toml，代码里不出现业务常量。
- 未拍板的事 → config/decisions.toml，value 留空。代码不会替业务选一个默认值。
- Demo 要能跑，就必须显式带 --demo-assumptions；此时每个被顶上的槽位都会
  记入 run manifest 的 assumptions_applied，演示时可直接投屏给业务看
  "哪几条结论其实是假定、需要你们拍板"。
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(RuntimeError):
    pass


class UndecidedSlotError(ConfigError):
    """有必填槽位既没有决策值，也不允许用演示假定。"""


@dataclass(frozen=True)
class Slot:
    key: str
    question: str
    owner: str
    allowed: tuple[str, ...]
    value: str = ""
    demo_assumption: str = ""
    required: bool = True
    blocks: str = ""
    due: str = "TBD"

    @property
    def decided(self) -> bool:
        return bool(self.value.strip())

    @property
    def has_assumption(self) -> bool:
        return bool(self.demo_assumption.strip())

    def validate(self, candidate: str, origin: str) -> str:
        if self.allowed and candidate not in self.allowed:
            raise ConfigError(
                f"槽位 {self.key} 的取值 {candidate!r}（来源 {origin}）不在允许集合 {list(self.allowed)} 内"
            )
        return candidate


@dataclass(frozen=True)
class Resolved:
    key: str
    value: str
    source: str            # "policy"（业务已拍板） | "demo_assumption"（演示假定）
    owner: str = ""
    question: str = ""

    @property
    def is_assumption(self) -> bool:
        return self.source == "demo_assumption"


@dataclass
class DecisionBook:
    slots: dict[str, Slot] = field(default_factory=dict)
    allow_demo_assumptions: bool = False
    _resolved: dict[str, Resolved] = field(default_factory=dict, init=False)

    @classmethod
    def load(cls, path: Path, *, allow_demo_assumptions: bool) -> "DecisionBook":
        data = _read_toml(path)
        slots: dict[str, Slot] = {}
        for raw in data.get("slot", []):
            slot = Slot(
                key=raw["key"],
                question=raw.get("question", ""),
                owner=raw.get("owner", ""),
                allowed=tuple(raw.get("allowed", ())),
                value=str(raw.get("value", "") or ""),
                demo_assumption=str(raw.get("demo_assumption", "") or ""),
                required=bool(raw.get("required", True)),
                blocks=raw.get("blocks", ""),
                due=raw.get("due", "TBD"),
            )
            if slot.key in slots:
                raise ConfigError(f"decisions.toml 中槽位 key 重复: {slot.key}")
            slots[slot.key] = slot
        return cls(slots=slots, allow_demo_assumptions=allow_demo_assumptions)

    # -- 查询 ------------------------------------------------------------- #
    @property
    def undecided(self) -> list[Slot]:
        return [s for s in self.slots.values() if not s.decided]

    def resolve(self, key: str) -> Resolved:
        if key in self._resolved:
            return self._resolved[key]
        try:
            slot = self.slots[key]
        except KeyError as exc:  # 代码引用了 decisions.toml 里不存在的槽位 → 配置漂移
            raise ConfigError(f"代码引用了未登记的槽位 {key!r}，请先在 config/decisions.toml 登记") from exc

        if slot.decided:
            resolved = Resolved(key, slot.validate(slot.value, "policy"), "policy", slot.owner, slot.question)
        elif self.allow_demo_assumptions and slot.has_assumption:
            resolved = Resolved(
                key, slot.validate(slot.demo_assumption, "demo_assumption"),
                "demo_assumption", slot.owner, slot.question,
            )
        else:
            raise UndecidedSlotError(
                f"槽位 {key} 未决策（责任人：{slot.owner or '未指定'}）：{slot.question}"
            )
        self._resolved[key] = resolved
        return resolved

    def resolve_required(self) -> dict[str, Resolved]:
        """启动时一次性校验所有必填槽位，缺什么一次性报出来，别跑到一半才炸。"""
        missing = [s for s in self.slots.values() if s.required and not s.decided]
        if missing and not self.allow_demo_assumptions:
            lines = [
                f"  - {s.key}: {s.question}（责任人：{s.owner or '未指定'}，待补：{s.blocks}）"
                for s in missing
            ]
            raise UndecidedSlotError(
                "以下业务结论尚未拍板，代码不代为选择：\n" + "\n".join(lines)
                + "\n如仅用于演示，可加 --demo-assumptions（manifest 会逐条记录）。"
            )
        unresolved = [s for s in missing if not s.has_assumption]
        if unresolved:
            lines = [f"  - {s.key}: {s.question}（责任人：{s.owner or '未指定'}）" for s in unresolved]
            raise UndecidedSlotError(
                "以下槽位未决策且没有登记演示假定，无法以演示模式运行：\n" + "\n".join(lines)
            )
        return {s.key: self.resolve(s.key) for s in self.slots.values() if s.required}

    # -- 输出 ------------------------------------------------------------- #
    def snapshot(self) -> list[dict[str, Any]]:
        rows = []
        for slot in self.slots.values():
            resolved = self._resolved.get(slot.key)
            rows.append({
                "key": slot.key,
                "question": slot.question,
                "owner": slot.owner,
                "due": slot.due,
                "decided_value": slot.value,
                "demo_assumption": slot.demo_assumption,
                "effective_value": resolved.value if resolved else "",
                "source": resolved.source if resolved else "unresolved",
                "blocks": slot.blocks,
            })
        return rows

    @property
    def assumptions_applied(self) -> list[dict[str, str]]:
        return [
            {"key": r.key, "assumed_value": r.value, "owner": r.owner, "question": r.question}
            for r in self._resolved.values() if r.is_assumption
        ]


# --------------------------------------------------------------------------- #
def set_slot_value(path: Path, key: str, value: str, allowed: tuple[str, ...] = ()) -> None:
    """把业务结论写回 decisions.toml 的 value 字段（只改 value，不动其他行）。

    演示现场用 `python -m leadpipe decide <key> <value>` 调用，避免手改 TOML 出错。
    """
    if value and allowed and value not in allowed:
        raise ConfigError(f"槽位 {key} 不允许取值 {value!r}，允许 {list(allowed)}")
    text = path.read_text(encoding="utf-8")
    blocks = text.split("[[slot]]")
    found = False
    rebuilt = [blocks[0]]
    for block in blocks[1:]:
        match = re.search(r'key = "([^"]+)"', block)
        if match and match.group(1) == key:
            found = True
            block = re.sub(r'value = "[^"]*"', f'value = "{value}"', block, count=1)
        rebuilt.append("[[slot]]" + block)
    if not found:
        raise ConfigError(f"decisions.toml 中没有槽位 {key}")
    path.write_text("".join(rebuilt), encoding="utf-8")


def _read_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"配置文件不存在: {path}")
    with path.open("rb") as fh:
        return tomllib.load(fh)


@dataclass
class SourceConfig:
    kind: str
    path: str
    encoding: str
    columns: dict[str, str]


@dataclass
class PipelineConfig:
    raw: dict[str, Any]
    path: Path
    sources: list[SourceConfig]
    reps: dict[str, list[str]]
    region_membership: dict[str, list[str]]
    municipalities: dict[str, str]
    legal_suffixes: list[str]
    null_tokens: list[str]
    blocking_keys: list[str]
    output_dir: Path
    state_file: Path

    @classmethod
    def load(cls, path: Path) -> "PipelineConfig":
        raw = _read_toml(path)
        sources = [
            SourceConfig(
                kind=key,
                path=value["path"],
                encoding=value.get("encoding", "utf-8-sig"),
                columns=dict(value.get("columns", {})),
            )
            for key, value in raw.get("sources", {}).items()
        ]
        if not sources:
            raise ConfigError("pipeline.toml 未配置任何 [sources.*]")
        return cls(
            raw=raw,
            path=path,
            sources=sources,
            reps={k: list(v) for k, v in raw.get("reps", {}).items()},
            region_membership={k: list(v) for k, v in raw.get("region_membership", {}).items()},
            municipalities=dict(raw.get("municipalities", {})),
            legal_suffixes=list(raw.get("normalization", {}).get("legal_suffixes", [])),
            null_tokens=list(raw.get("normalization", {}).get("null_tokens", [])),
            blocking_keys=list(raw.get("dedupe", {}).get("blocking_keys", ["phone", "company"])),
            output_dir=Path(raw.get("sink", {}).get("output_dir", "out")),
            state_file=Path(raw.get("state", {}).get("path", "state/pipeline-state.json")),
        )
