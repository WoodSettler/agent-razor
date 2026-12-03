"""编排：一次 run 的完整链路。

    ingest → normalize → region → dedupe → arbitrate → assign → sink

每个阶段只依赖上一阶段的输出类型，因此任何一条业务结论拍板后，
改动范围都是"一个槽位取值"或"一个策略类"，不会牵动全链路。
"""

from __future__ import annotations

import hashlib
import platform
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .arbitrate import arbitrate
from .assign import AssignmentState, make_assigner
from .config import DecisionBook, PipelineConfig
from .dedupe import cluster_leads
from .ingest import read_source
from .models import (
    Assignment,
    AssignmentStatus,
    ClusterStatus,
    LeadCluster,
    LeadFlag,
    Region,
    RunResult,
    SourceKind,
    digest,
)
from .normalize import build_lead
from .region import RegionResolver
from .sink import make_sink

SLOT_PHONE_EMPTY = "phone_empty_name_only"
SLOT_ASSIGN = "intra_region_assignment"
SLOT_ARBITRATION = "cross_region_arbitration"
SLOT_FUZZY = "company_alias_similarity"
SLOT_SINK = "crm_write_api"
SLOT_HISTORY = "history_dirty_data"


@dataclass
class RunOptions:
    workspace: Path = Path(".")
    config_path: Path = Path("config/pipeline.toml")
    decisions_path: Path = Path("config/decisions.toml")
    allow_demo_assumptions: bool = False
    reset_state: bool = False
    out_dir: Path | None = None


@dataclass
class Pipeline:
    options: RunOptions
    config: PipelineConfig = field(init=False)
    decisions: DecisionBook = field(init=False)

    def __post_init__(self) -> None:
        workspace = self.options.workspace.resolve()
        self.config = PipelineConfig.load(workspace / self.options.config_path)
        self.decisions = DecisionBook.load(
            workspace / self.options.decisions_path,
            allow_demo_assumptions=self.options.allow_demo_assumptions,
        )

    # ------------------------------------------------------------------ #
    def run(self) -> RunResult:
        options = self.options
        workspace = options.workspace.resolve()
        generated_at = datetime.now().replace(microsecond=0)
        resolved = self.decisions.resolve_required()          # 未拍板就大声失败，不猜
        values = {key: item.value for key, item in resolved.items()}
        sources = {key: item.source for key, item in resolved.items()}

        result = RunResult(
            run_id="pending",
            generated_at=generated_at.isoformat(sep=" "),
            decisions=values,
            decision_sources=sources,
            assumptions_applied=self.decisions.assumptions_applied,
        )

        # ---- 1. 采集 -------------------------------------------------- #
        rows = []
        for source_cfg in self.config.sources:
            source_rows, stats = read_source(source_cfg, workspace)
            rows.extend(source_rows)
            result.ingest_stats[source_cfg.kind] = stats.to_dict()
            result.add_event("ingest", f"{SourceKind(source_cfg.kind).label} 读入 {stats.kept_rows} 行",
                             source=source_cfg.kind, rows=stats.kept_rows,
                             skipped_blank=stats.skipped_blank,
                             skipped_repeated_header=stats.skipped_repeated_header,
                             missing_columns=stats.missing_columns)

        # ---- 2. 归一化 ------------------------------------------------ #
        leads = [build_lead(row, self._columns_for(row.source), self.config.legal_suffixes,
                            self.config.null_tokens)
                 for row in rows]
        result.leads = leads          # 后续阶段（仲裁取首次接触时间等）都要用，必须在此就位
        unusable = [lead for lead in leads if not lead.usable_keys]
        result.add_event(
            "normalize",
            f"归一化 {len(leads)} 条；无可用判重键 {len(unusable)} 条（未丢弃，进待处理队列）",
            no_key=len(unusable),
            missing_phone=sum(1 for l in leads if LeadFlag.MISSING_PHONE in l.flags),
            invalid_phone=sum(1 for l in leads if LeadFlag.INVALID_PHONE in l.flags),
            non_mobile=sum(1 for l in leads if LeadFlag.NON_MOBILE_PHONE in l.flags),
        )

        # ---- 3. 地域解析 ---------------------------------------------- #
        resolver = RegionResolver(self.config.region_membership, self.config.municipalities)
        resolver.annotate(leads)
        result.add_event("region", "地域解析完成", by_region=_count_by(leads, lambda l: l.region_hint))
        if not self.config.region_membership:
            result.add_event("region", "警告：pipeline.toml 未配置 [region_membership]，全部线索将无法归属",
                             level="warn")

        # ---- 4. 判重 -------------------------------------------------- #
        dedupe = cluster_leads(
            leads,
            name_only_policy=values[SLOT_PHONE_EMPTY],
            fuzzy_threshold=float(values[SLOT_FUZZY]),
        )
        result.clusters = dedupe.clusters
        result.dedupe_stats = dedupe.stats
        result.add_event(
            "dedupe",
            f"{len(leads)} 条 → {len(dedupe.clusters)} 个簇（减少 {len(leads) - len(dedupe.clusters)} 条重复）",
            **dedupe.stats,
        )

        # ---- 5. 仲裁 -------------------------------------------------- #
        outcome = arbitrate(
            dedupe.clusters,
            result.leads_by_id,
            dedupe.company_conflicts,
            policy=values[SLOT_ARBITRATION],
        )
        result.cases = outcome.cases
        result.add_event("arbitrate", f"跨区/同名冲突 {len(outcome.cases)} 件进入仲裁",
                         cases=len(outcome.cases), blocked=len(outcome.blocked_cluster_ids))

        # ---- 6. 分配 -------------------------------------------------- #
        state_path = workspace / self.config.state_file
        if options.reset_state and state_path.exists():
            state_path.unlink()
        state = AssignmentState.load(state_path, self.config.reps)
        result.state_before = state.snapshot()
        assigner = make_assigner(values[SLOT_ASSIGN], self.config.reps, state)

        assignments = self._assign(dedupe.clusters, outcome, assigner, values, sources)
        result.assignments = assignments
        state.save(state_path)
        result.state_after = state.snapshot()
        result.add_event("assign", f"分配完成，策略 {values[SLOT_ASSIGN]}",
                         **_status_counts(assignments))

        # ---- 7. 出站 -------------------------------------------------- #
        result.counts = self._counts(leads, dedupe.clusters, assignments, outcome)
        result.run_id = self._make_run_id(workspace, values)
        sink = make_sink(values[SLOT_SINK])
        out_dir = Path(options.out_dir) if options.out_dir else (workspace / self.config.output_dir)
        result.output_dir = str(out_dir)
        written = sink.write(result, Path(out_dir))
        result.add_event("sink", f"落盘 {len(written)} 个文件（模式 {sink.mode}）",
                         files=[Path(p).name for p in written])
        return result

    # ------------------------------------------------------------------ #
    def _columns_for(self, source: SourceKind) -> dict[str, str]:
        for source_cfg in self.config.sources:
            if source_cfg.kind == source.value:
                return source_cfg.columns
        raise KeyError(f"未找到数据源配置: {source.value}")

    def _assign(
        self,
        clusters: list[LeadCluster],
        outcome,
        assigner,
        values: dict[str, str],
        sources: dict[str, str],
    ) -> list[Assignment]:
        assignments: list[Assignment] = []
        for cluster in sorted(clusters, key=lambda c: c.cluster_id):
            cid = cluster.cluster_id
            region: Region | None = outcome.forced_region.get(cid) or cluster.region
            notes = list(outcome.notes_by_cluster.get(cid, [])) + list(cluster.notes)

            if cid in outcome.blocked_cluster_ids:
                assignments.append(Assignment(
                    cluster_id=cid, region=region, owner=None,
                    status=AssignmentStatus.CROSS_REGION_CONFLICT,
                    strategy=values[SLOT_ARBITRATION],
                    decided_by=_decided_by(sources, SLOT_ARBITRATION), notes=notes,
                ))
                continue
            if cluster.status is ClusterStatus.NEEDS_REVIEW:
                assignments.append(Assignment(
                    cluster_id=cid, region=region, owner=None,
                    status=AssignmentStatus.PENDING_REVIEW,
                    strategy="none", decided_by=_decided_by(sources, SLOT_PHONE_EMPTY), notes=notes,
                ))
                continue
            if region is None:
                assignments.append(Assignment(
                    cluster_id=cid, region=None, owner=None,
                    status=AssignmentStatus.NO_REGION, strategy="none",
                    decided_by="policy", notes=notes + ["地域无法识别，需人工补省份"],
                ))
                continue
            owner = assigner.pick(region, cid)
            assignments.append(Assignment(
                cluster_id=cid, region=region, owner=owner,
                status=AssignmentStatus.ASSIGNED if owner else AssignmentStatus.NO_OWNER,
                strategy=assigner.name, decided_by=_decided_by(sources, SLOT_ASSIGN), notes=notes,
            ))
        return assignments

    def _counts(self, leads, clusters, assignments, outcome) -> dict[str, object]:
        by_status: dict[str, int] = {}
        by_region: dict[str, int] = {}
        for item in assignments:
            by_status[item.status.value] = by_status.get(item.status.value, 0) + 1
            if item.status is AssignmentStatus.ASSIGNED:
                by_region[item.region.value] = by_region.get(item.region.value, 0) + 1
        return {
            "leads_in": len(leads),
            "clusters": len(clusters),
            "duplicates_removed": len(leads) - len(clusters),
            "auto_merged": sum(1 for c in clusters if c.status is ClusterStatus.AUTO_MERGED),
            "needs_review": sum(1 for c in clusters if c.status is ClusterStatus.NEEDS_REVIEW),
            "singletons": sum(1 for c in clusters if c.status is ClusterStatus.SINGLETON),
            "arbitration_cases": len(outcome.cases),
            "by_region": by_region,
            **by_status,
        }

    def _make_run_id(self, workspace: Path, values: dict[str, str]) -> str:
        parts: list[str] = []
        for source_cfg in self.config.sources:
            full = workspace / source_cfg.path
            parts.append(hashlib.sha256(full.read_bytes()).hexdigest() if full.exists() else "missing")
        parts.extend(f"{k}={v}" for k, v in sorted(values.items()))
        parts.append(platform.python_version())
        return f"R-{digest(*parts, size=12)}"


def _decided_by(sources: dict[str, str], slot: str) -> str:
    return "policy" if sources.get(slot) == "policy" else f"demo_assumption:{slot}"


def _count_by(items, key) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        value = key(item)
        name = value.value if value is not None else "未识别"
        out[name] = out.get(name, 0) + 1
    return out


def _status_counts(assignments: list[Assignment]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in assignments:
        out[item.status.value] = out.get(item.status.value, 0) + 1
    return out


def run_pipeline(options: RunOptions) -> RunResult:
    return Pipeline(options).run()
