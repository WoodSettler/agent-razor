"""地域归属：省份/城市 -> 大区。

只认配置里明确写了的映射；匹配不到就是"区外/未覆盖"，进待办队列，
绝不做"就近归入某个大区"这类猜测 —— 猜错的成本是销售白跑一趟，
而且事后无法从记录里看出当初是猜的。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .models import Region
from .normalize import clean_text


@dataclass(frozen=True)
class RegionRule:
    match: str
    region: Region
    confirmed: bool


class RegionRouter:
    def __init__(self, routing_cfg: dict[str, Any]) -> None:
        self.unknown_region = Region(routing_cfg.get("unknown_region", Region.UNKNOWN.value))
        self.out_of_scope_region = Region(
            routing_cfg.get("out_of_scope_region", Region.OUT_OF_SCOPE.value)
        )
        self.rules: list[RegionRule] = [
            RegionRule(
                match=clean_text(e.get("match", "")),
                region=Region(e.get("region", "")),
                confirmed=bool(e.get("confirmed", False)),
            )
            for e in routing_cfg.get("entries", [])
            if e.get("match")
        ]

    def resolve(self, province: str, city: str) -> tuple[Region, str, bool]:
        """返回 (大区, 依据字段, 口径是否已确认)。"""
        prov = clean_text(province)
        ct = clean_text(city)
        for field_name, value in (("province", prov), ("city", ct)):
            if not value:
                continue
            for rule in self.rules:
                # 前缀匹配："内蒙古自治区"、"广东省"、"上海市" 都能命中
                if value.startswith(rule.match):
                    return rule.region, field_name, rule.confirmed
        if not prov and not ct:
            return self.unknown_region, "none", False
        return self.out_of_scope_region, "province_or_city", True

    @property
    def unconfirmed_matches(self) -> list[str]:
        return [f"{r.match} -> {r.region}" for r in self.rules if not r.confirmed]

    def find_unconfirmed(self, province: str, city: str) -> Optional[str]:
        prov = clean_text(province)
        ct = clean_text(city)
        for value in (prov, ct):
            if not value:
                continue
            for rule in self.rules:
                if value.startswith(rule.match) and not rule.confirmed:
                    return f"{rule.match} -> {rule.region}"
        return None
