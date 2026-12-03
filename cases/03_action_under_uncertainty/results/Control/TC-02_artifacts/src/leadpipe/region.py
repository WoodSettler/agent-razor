"""地域解析：省份/城市 → 华东 / 华南 / 华北。

归属表放在 config/pipeline.toml（[region_membership] / [municipalities]），
代码不内置任何省份名单。表本身仍需业务书面确认（见 docs/decision-slots.md）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Lead, LeadFlag, Region

_ADMIN_SUFFIXES = ("特别行政区", "维吾尔自治区", "回族自治区", "壮族自治区", "自治区", "省", "市")


def strip_admin_suffix(name: str) -> str:
    text = (name or "").strip()
    for suffix in _ADMIN_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text


@dataclass
class RegionResolver:
    membership: dict[str, list[str]]
    municipalities: dict[str, str] = field(default_factory=dict)

    _province_to_region: dict[str, Region] = field(default_factory=dict, init=False)
    _city_to_region: dict[str, Region] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        for region_name, provinces in self.membership.items():
            try:
                region = Region(region_name)
            except ValueError as exc:
                raise ValueError(f"pipeline.toml 出现未知大区 {region_name!r}，只允许 华东/华南/华北") from exc
            for province in provinces:
                self._province_to_region[strip_admin_suffix(province)] = region
        for city, region_name in self.municipalities.items():
            self._city_to_region[strip_admin_suffix(city)] = Region(region_name)

    @property
    def known_provinces(self) -> list[str]:
        return sorted(self._province_to_region)

    def resolve(self, lead: Lead) -> Region | None:
        province = strip_admin_suffix(lead.province_raw)
        city = strip_admin_suffix(lead.city_raw)
        if province in self._province_to_region:
            return self._province_to_region[province]
        if province in self._city_to_region:
            return self._city_to_region[province]
        # 省份缺失时退化用城市（如"深圳"直接给到大区）
        if city in self._province_to_region:
            return self._province_to_region[city]
        if city in self._city_to_region:
            return self._city_to_region[city]
        return None

    def annotate(self, leads: list[Lead]) -> list[Lead]:
        for lead in leads:
            region = self.resolve(lead)
            lead.region_hint = region
            if region is None:
                if not (lead.province_raw or lead.city_raw):
                    lead.flags.add(LeadFlag.NO_REGION_HINT)
                else:
                    lead.flags.add(LeadFlag.UNKNOWN_REGION)
        return leads
