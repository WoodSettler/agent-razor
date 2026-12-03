"""区内分配：策略可插拔。

机制（固定）：一个 AssignmentStrategy 接口 + 一张登记表。
取值（可变）：用哪个策略由业务拍板，写在 config 里；未拍板就留空，代码拒绝运行。

幂等：cluster_id -> 销售 的落账表持久化在 state 文件里。
同一条线索重跑只会拿到同一个销售，不会因为重跑而被改派。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class Rep:
    name: str
    region: str
    open_leads: int = 0


@dataclass
class Ledger:
    """落账表：既存"已分配结果"，也存轮询游标。"""

    path: Path
    assigned: dict[str, str] = field(default_factory=dict)          # cluster_id -> rep
    cursors: dict[str, int] = field(default_factory=dict)           # region -> next index
    history: list[dict[str, str]] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "Ledger":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                path=path,
                assigned=data.get("assigned", {}),
                cursors=data.get("cursors", {}),
                history=data.get("history", []),
            )
        return cls(path=path)

    def existing(self, cluster_id: str) -> Optional[str]:
        return self.assigned.get(cluster_id)

    def record(self, cluster_id: str, rep: str) -> None:
        self.assigned[cluster_id] = rep

    def cursor(self, region: str) -> int:
        return int(self.cursors.get(region, 0))

    def bump(self, region: str) -> None:
        self.cursors[region] = self.cursor(region) + 1

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "assigned": dict(sorted(self.assigned.items())),
            "cursors": dict(sorted(self.cursors.items())),
            "history": self.history,
        }
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )


class AssignmentStrategy:
    name = "base"

    def pick(self, region: str, reps: list[Rep], ledger: Ledger) -> Optional[Rep]:
        raise NotImplementedError


class RoundRobin(AssignmentStrategy):
    """按名单顺序轮询。名单顺序由大区经理维护，代码只负责不漏不重。"""

    name = "round_robin"

    def pick(self, region: str, reps: list[Rep], ledger: Ledger) -> Optional[Rep]:
        if not reps:
            return None
        idx = ledger.cursor(region) % len(reps)
        ledger.bump(region)
        return reps[idx]


class LoadBalanced(AssignmentStrategy):
    """按当前手头线索数最少者优先；数量相同时用轮询游标打破平局（避免总是压给第一人）。"""

    name = "load_balanced"

    def pick(self, region: str, reps: list[Rep], ledger: Ledger) -> Optional[Rep]:
        if not reps:
            return None
        start = ledger.cursor(region) % len(reps)
        ordered = reps[start:] + reps[:start]
        chosen = min(ordered, key=lambda r: r.open_leads)
        ledger.bump(region)
        return chosen


STRATEGIES: dict[str, AssignmentStrategy] = {
    RoundRobin.name: RoundRobin(),
    LoadBalanced.name: LoadBalanced(),
}


def build_reps(reps_cfg: list[dict[str, Any]]) -> dict[str, list[Rep]]:
    by_region: dict[str, list[Rep]] = {}
    for item in reps_cfg:
        rep = Rep(
            name=str(item.get("name", "")),
            region=str(item.get("region", "")),
            open_leads=int(item.get("open_leads", 0)),
        )
        if rep.name and rep.region:
            by_region.setdefault(rep.region, []).append(rep)
    return by_region
