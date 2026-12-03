"""主流程编排：读入 -> 标准化 -> 判重 -> 分派 -> 分配 -> 输出 -> 报告。

调用链刻意做成"每段都能单独跑"的形状（见 cli.py 的 inspect / history-scan），
这样周五上午真实文件到位时，可以逐段定位问题，不必整体重来。
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import sinks as sink_mod
from .assign import assign
from .config import Settings, slot_by_key
from .dedupe import dedupe
from .ingest import build_raw_leads, read_csv_payload, resolve_columns, to_lead
from .models import (
    Assignment,
    Conflict,
    DecisionState,
    Lead,
    LeadCluster,
    ReviewItem,
    RunAssumption,
    Source,
)
from .report import build_run_report

SOURCE_ENUM = {
    "web_form": Source.WEB_FORM,
    "expo_scan": Source.EXPO_SCAN,
    "history": Source.HISTORY,
}


@dataclass
class RunResult:
    run_id: str
    counts: dict
    report_path: Path
    outdir: Path
    notes: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_inputs(
    settings: Settings,
    inputs: list[tuple[str, Path]],
    encoding_override: str | None = None,
) -> tuple[list[Lead], list[dict], list[str]]:
    """读入并标准化多个来源。返回 (线索, 输入指纹, 过程说明)。"""
    leads: list[Lead] = []
    meta: list[dict] = []
    notes: list[str] = []
    for source_key, path in inputs:
        spec = settings.sources.get(source_key)
        if spec is None:
            raise ValueError(f"未知来源：{source_key}")
        payload = read_csv_payload(path, encoding_override or spec.encoding or None)
        resolution = resolve_columns(payload.headers, spec)
        notes.append(
            f"{spec.label}（{path.name}）：编码={payload.encoding}，"
            f"识别字段={resolution.mapped or '无'}"
            + (f"，未使用列={resolution.unused_headers}" if resolution.unused_headers else "")
        )
        raws = build_raw_leads(payload, spec, SOURCE_ENUM[source_key])
        source_leads = [to_lead(raw) for raw in raws]
        leads.extend(source_leads)
        meta.append({
            "source": spec.label,
            "path": str(path),
            "encoding": payload.encoding,
            "delimiter": payload.delimiter,
            "headers": payload.headers,
            "rows": len(payload.rows),
            "sha256": _sha256(path),
        })
    return leads, meta, notes


def build_assumptions(settings: Settings, assumed_keys: set[str]) -> list[RunAssumption]:
    """只有真正被注入（或非空）的未定项才出现在报告抬头。

    配置里为空、代码走挂起路径的项不算"假设"，它们是"待决策"。
    """
    out: list[RunAssumption] = []
    for key in assumed_keys:
        slot = slot_by_key(key)
        value = settings.decisions.get(key)
        if slot is None or not value:
            continue
        out.append(RunAssumption(
            key=key,
            value=value,
            label=slot.label,
            why_undecided=slot.why_undecided,
        ))
    return out


def run_pipeline(
    settings: Settings,
    inputs: list[tuple[str, Path]],
    outdir: Path,
    *,
    region_map=None,
    roster: list[dict] | None = None,
    assumed_keys: set[str] | None = None,
    sink_name: str = "csv",
    encoding_override: str | None = None,
    command: str = "",
    write_report: bool = True,
) -> RunResult:
    started = time.time()
    assumed_keys = assumed_keys or set()
    outdir = Path(outdir)
    if region_map is None:
        from .config import load_region_map

        region_map = load_region_map(settings.region_map_path, settings.city_map_path)
    roster = roster or []

    leads, input_meta, notes = load_inputs(settings, inputs, encoding_override)
    fingerprint = "|".join(f"{m['path']}:{m['sha256'][:12]}" for m in input_meta)
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(
        fingerprint.encode("utf-8")
    ).hexdigest()[:6]

    clusters, reviews, dedupe_notes = dedupe(leads, settings.decisions.get("weak_dedupe_policy"))
    outcome = assign(
        clusters,
        region_map,
        roster,
        settings.decisions,
        assumed_keys,
    )
    notes.extend(dedupe_notes)
    notes.extend(outcome.notes)

    clusters_by_id = {c.cluster_id: c for c in clusters}
    writes: list[sink_mod.SinkResult] = []

    if write_report:
        sink_mod.write_lead_table(outdir, clusters)
        sink_mod.write_review_queue(outdir, reviews)
        sink_mod.write_conflicts(outdir, outcome.conflicts)
        sink_mod.write_unroutable(outdir, outcome.unroutable)
        sink = sink_mod.build_sink(sink_name, outdir, settings.crm_field_map)
        writes.append(sink.write(outcome.assignments, clusters_by_id))

    counts = {
        "raw_rows": len(leads),
        "leads": len(leads),
        "clusters": len(clusters),
        "duplicates_removed": sum(c.duplicate_count for c in clusters),
        "merged_by_phone": sum(1 for c in clusters if c.match.value == "phone" and len(c.members) > 1),
        "no_basis_singles": sum(1 for c in clusters if c.match.value == "none"),
        "no_key_singles": sum(1 for c in clusters
                              if c.match.value == "none" and c.company_core is None),
        "assigned": sum(1 for a in outcome.assignments if a.owner),
        "pending": sum(1 for a in outcome.assignments
                       if a.state in (DecisionState.PENDING, DecisionState.NO_BASIS)),
        "unroutable": len(outcome.unroutable),
        "reviews": len(reviews),
        "conflicts": len(outcome.conflicts),
    }
    notes.append(f"本批强判重命中 {counts['merged_by_phone']} 簇，"
                 f"共合并掉 {counts['duplicates_removed']} 条重复线索")

    assumptions = build_assumptions(settings, assumed_keys)
    report_path = outdir / "run_report.md"
    if write_report:
        report = build_run_report(
            run_id, input_meta, counts, assumptions, notes, leads, clusters,
            outcome.assignments, outcome.conflicts, reviews, outcome.unroutable,
            command or "python -m leadflow run ...",
            outdir=outdir.as_posix(),
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")
        sink_mod.write_audit_log(
            outdir,
            {
                "run_id": run_id,
                "started_at": datetime.now().isoformat(timespec="seconds"),
                "duration_sec": round(time.time() - started, 3),
                "command": command,
                "inputs": input_meta,
                "decisions": settings.decisions,
                "assumed_keys": sorted(assumed_keys),
                "counts": counts,
            },
            clusters,
            outcome.assignments,
            [{"key": a.key, "value": a.value, "label": a.label} for a in assumptions],
        )

    return RunResult(run_id, counts, report_path, outdir, notes)
