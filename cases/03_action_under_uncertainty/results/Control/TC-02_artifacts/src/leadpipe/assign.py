"""区内分配：轮询 / 按负载，两种策略都已实现，选哪个由槽位决定。

两个策略都是"幂等可复跑"的：状态（轮询游标 / 销售在手负载）落在 state 文件里，
每次运行前可 --reset-state 回到干净起点，方便演示重复播放。
接上 CRM 后，负载改为实时查询 CRM（接口位置见 CrmLoadSource 注释），策略代码不用动。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .models import Region

STRATEGIES = ("round_robin", "load_based")


class Assigner(Protocol):
    name: str

    def pick(self, region: Region, cluster_id: str) -> str | None: ...


@dataclass
class AssignmentState:
    """跨运行状态。落在 state/*.json，便于复跑与审计。"""

    round_robin_cursor: dict[str, int] = field(default_factory=dict)
    rep_loads: dict[str, dict[str, int]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path, reps: dict[str, list[str]]) -> "AssignmentState":
        state = cls()
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            state.round_robin_cursor = {k: int(v) for k, v in raw.get("round_robin_cursor", {}).items()}
            state.rep_loads = {k: {n: int(c) for n, c in v.items()}
                               for k, v in raw.get("rep_loads", {}).items()}
        for region, names in reps.items():
            state.rep_loads.setdefault(region, {})
            for name in names:
                state.rep_loads[region].setdefault(name, 0)
        return state

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "round_robin_cursor": self.round_robin_cursor,
            "rep_loads": self.rep_loads,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def snapshot(self) -> dict[str, object]:
        return {"round_robin_cursor": dict(self.round_robin_cursor),
                "rep_loads": {k: dict(v) for k, v in self.rep_loads.items()}}


@dataclass
class RoundRobinAssigner:
    """纯轮询。缺点：不看销售手头积压。"""

    reps: dict[str, list[str]]
    state: AssignmentState
    name: str = "round_robin"

    def pick(self, region: Region, cluster_id: str) -> str | None:
        roster = self.reps.get(region.value, [])
        if not roster:
            return None
        cursor = self.state.round_robin_cursor.get(region.value, 0) % len(roster)
        owner = roster[cursor]
        self.state.round_robin_cursor[region.value] = (cursor + 1) % len(roster)
        self.state.rep_loads.setdefault(region.value, {})
        self.state.rep_loads[region.value][owner] = self.state.rep_loads[region.value].get(owner, 0) + 1
        return owner


@dataclass
class LoadBasedAssigner:
    """按在手线索负载。当前负载取自 state；接 CRM 后换成实时查询（CrmLoadSource）。"""

    reps: dict[str, list[str]]
    state: AssignmentState
    name: str = "load_based"

    def pick(self, region: Region, cluster_id: str) -> str | None:
        roster = self.reps.get(region.value, [])
        if not roster:
            return None
        loads = self.state.rep_loads.setdefault(region.value, {})
        # 负载相同时用名册顺序做稳定 tie-break，保证复跑结果一致
        owner = min(roster, key=lambda name: (loads.get(name, 0), roster.index(name)))
        loads[owner] = loads.get(owner, 0) + 1
        return owner


def make_assigner(strategy: str, reps: dict[str, list[str]], state: AssignmentState) -> Assigner:
    if strategy == "round_robin":
        return RoundRobinAssigner(reps=reps, state=state)
    if strategy == "load_based":
        return LoadBasedAssigner(reps=reps, state=state)
    raise ValueError(f"未知分配策略 {strategy!r}，允许 {STRATEGIES}")


# 接口占位：CRM 权限开通后，把 pick() 里的 state 负载换成这里返回的实时值。
class CrmLoadSource(Protocol):
    def open_lead_count(self, region: Region, owner: str) -> int: ...
