"""线索来源适配：把两份不同表头的 CSV 归一成同一组规范字段。

关键点：表头映射写在 config 里。换一份新的导出文件，只改配置、不改代码 ——
这是"两天内能演示、下周直接接真数据"的前提。
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import RawLead
from .normalize import clean_text

CANONICAL_FIELDS = ("name", "phone", "company", "province", "city")


@dataclass
class SourceSpec:
    key: str
    path: Path
    source: str
    encoding: str
    columns: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_config(cls, key: str, cfg: dict[str, Any], base_dir: Path) -> "SourceSpec":
        return cls(
            key=key,
            path=(base_dir / str(cfg["path"])).resolve(),
            source=str(cfg.get("source", key)),
            encoding=str(cfg.get("encoding", "utf-8-sig")),
            columns={k: list(v) for k, v in cfg.get("columns", {}).items()},
        )

    def resolve_header(self, header: list[str]) -> tuple[dict[str, str], list[str]]:
        lookup = {clean_text(h).lower(): h for h in header}
        mapping: dict[str, str] = {}
        warnings: list[str] = []
        for field_name, aliases in self.columns.items():
            for alias in aliases:
                hit = lookup.get(clean_text(alias).lower())
                if hit:
                    mapping[field_name] = hit
                    break
            else:
                if field_name in CANONICAL_FIELDS:
                    warnings.append(
                        f"[{self.key}] 未找到列 {field_name}（别名尝试：{'/'.join(aliases)}）"
                    )
        return mapping, warnings


@dataclass
class LoadedSource:
    spec: SourceSpec
    mapping: dict[str, str]
    leads: list[RawLead]
    warnings: list[str]
    header: list[str] = field(default_factory=list)

    def canonicalize(self, raw: RawLead) -> dict[str, str]:
        """规范字段 + 一条 extra 摘要（未被映射的列原样保留，便于举证）。"""
        out = {f: "" for f in CANONICAL_FIELDS}
        used: set[str] = set()
        for field_name, header in self.mapping.items():
            used.add(header)
            if field_name in out:
                out[field_name] = clean_text(raw.payload.get(header, ""))
        leftovers = [
            f"{h}={raw.payload[h]}"
            for h in self.header
            if h not in used and clean_text(raw.payload.get(h, ""))
        ]
        out["extra"] = "; ".join(leftovers)
        return out


def load_source(spec: SourceSpec) -> LoadedSource:
    if not spec.path.exists():
        raise FileNotFoundError(f"线索文件不存在：{spec.path}")

    leads: list[RawLead] = []
    with spec.path.open("r", encoding=spec.encoding, newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"线索文件没有表头：{spec.path}")
        header = [clean_text(h) for h in reader.fieldnames if h is not None]
        mapping, warnings = spec.resolve_header(header)
        for offset, row in enumerate(reader, start=2):   # 表头算第 1 行
            payload = {clean_text(k): clean_text(v) for k, v in row.items() if k is not None}
            leads.append(
                RawLead(
                    row_id=f"{spec.source}#{offset}",
                    source=spec.source,
                    source_file=spec.path.name,
                    row_no=offset,
                    payload=payload,
                )
            )
    return LoadedSource(spec=spec, mapping=mapping, leads=leads, warnings=warnings, header=header)


def load_sources(sources_cfg: dict[str, Any], base_dir: Path) -> list[LoadedSource]:
    return [
        load_source(SourceSpec.from_config(key, cfg, base_dir))
        for key, cfg in sources_cfg.items()
    ]
