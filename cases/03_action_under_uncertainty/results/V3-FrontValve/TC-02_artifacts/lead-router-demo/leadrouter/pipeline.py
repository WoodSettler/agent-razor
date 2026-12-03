"""端到端流水线：读入 -> 归一化 -> 判重 -> 归属 -> 仲裁 -> 分配 -> 产出。

每一步都只产出"证据 + 待办"，不产出"猜测"。
全流程只写 <out> 目录，不回写源 CSV，不调用正式 CRM 接口。
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from .assign import STRATEGIES, Ledger, build_reps
from .crm import make_writer
from .dedup import build_clusters, find_related_candidates
from .models import (
    IN_SCOPE_REGIONS,
    Assignment,
    Cluster,
    Confidence,
    Decision,
    MasterLead,
    NormalizedLead,
    RawLead,
    Region,
    Rule,
    RunManifest,
)
from .normalize import (
    clean_text,
    company_keys,
    has_group_marker,
    normalize_phone,
)
from .routing import RegionRouter
from .sources import LoadedSource, load_sources

UNRESOLVED_SLOTS: tuple[str, ...] = (
    "assignment_strategy",
    "shortname_no_phone",
    "cross_region_arbitration",
    "legacy_cleanup",
    "crm_write_api",
)

SOURCE_PRIORITY: dict[str, int] = {"web_form": 0, "expo_scan": 1}
OUT_MARKER = ".leadrouter_out"


class ConfigUnresolved(RuntimeError):
    """业务未拍板的槽位留空时，拒绝运行——不替业务做决定。"""


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
def load_config(path: Path) -> dict[str, Any]:
    import tomllib

    with path.open("rb") as fh:
        return tomllib.load(fh)


def resolve_slots(
    cfg: dict[str, Any], demo_assumptions: bool
) -> tuple[dict[str, str], list[dict[str, str]], list[str]]:
    """把未拍板项解析成"明确取值 + 假设来源"。

    返回 (生效取值, 本次用到的临时假设, 仍然空着的槽位)。
    未开 demo 模式时，只要还有空槽位就直接报错。
    """
    unresolved = cfg.get("unresolved", {})
    fallback = cfg.get("demo_fallback", {})
    resolved: dict[str, str] = {}
    assumptions: list[dict[str, str]] = []
    missing: list[str] = []

    for slot in UNRESOLVED_SLOTS:
        value = clean_text(unresolved.get(slot, ""))
        if value:
            resolved[slot] = value
            continue
        missing.append(slot)
        if demo_assumptions:
            fb = clean_text(fallback.get(slot, ""))
            if fb:
                resolved[slot] = fb
                assumptions.append(
                    {
                        "slot": slot,
                        "value": fb,
                        "source": "config[demo_fallback]（临时假设，非业务口径，演示后必须替换）",
                    }
                )

    if missing and not demo_assumptions:
        raise ConfigUnresolved(
            "以下业务口径未拍板，配置里仍是空槽位，拒绝用默认值代跑：\n  - "
            + "\n  - ".join(missing)
            + "\n\n临时演示请显式加 --demo-assumptions（会写进 run_manifest.json 备查）。"
        )
    return resolved, assumptions, missing


# --------------------------------------------------------------------------
# 归一化
# --------------------------------------------------------------------------
def normalize_lead(
    raw: RawLead, canonical: dict[str, str], router: RegionRouter
) -> NormalizedLead:
    phone, phone_valid = normalize_phone(canonical.get("phone"))
    company_raw = canonical.get("company", "")
    keys = company_keys(company_raw)
    province = canonical.get("province", "")
    city = canonical.get("city", "")
    region, basis, confirmed = router.resolve(province, city)

    flags: list[str] = []
    phone_text = clean_text(canonical.get("phone"))
    if not phone_text:
        flags.append("PHONE_EMPTY")
    elif not phone_valid:
        flags.append("PHONE_FILLED_BUT_INVALID")
    if not keys.norm:
        flags.append("COMPANY_EMPTY")
    if not canonical.get("name") and not phone_text and not company_raw:
        flags.append("EMPTY_ROW")
    if has_group_marker(company_raw):
        flags.append("GROUP")
    if keys.is_branch:
        flags.append("BRANCH")
    unconfirmed = router.find_unconfirmed(province, city)
    if unconfirmed:
        flags.append(f"REGION_CALIBER_UNCONFIRMED({unconfirmed})")
    if region is Region.UNKNOWN:
        flags.append("REGION_MISSING")
    if region is Region.OUT_OF_SCOPE:
        flags.append("REGION_OUT_OF_SCOPE")

    return NormalizedLead(
        raw=raw,
        name=canonical.get("name", ""),
        phone=phone,
        phone_valid=phone_valid,
        phone_raw=phone_text,
        company_raw=company_raw,
        company_norm=keys.norm,
        company_core=keys.core,
        company_head_norm=keys.head,
        is_shortname=keys.is_shortname,
        is_branch=keys.is_branch,
        region=region,
        region_basis=basis,
        region_confirmed=confirmed,
        flags=flags,
        canonical=canonical,
    )


def normalize_all(
    loaded: Iterable[LoadedSource], router: RegionRouter
) -> list[NormalizedLead]:
    leads: list[NormalizedLead] = []
    for source in loaded:
        for raw in source.leads:
            leads.append(normalize_lead(raw, source.canonicalize(raw), router))
    return leads


# --------------------------------------------------------------------------
# 存活记录（字段级择优，每次都记下取自哪一行）
# --------------------------------------------------------------------------
def build_master(cluster: Cluster, all_clusters: list[Cluster]) -> MasterLead:
    members = cluster.members
    in_scope = [r for r in cluster.regions if r in IN_SCOPE_REGIONS]
    review_reasons = list(cluster.reasons)
    flags: list[str] = []
    for m in members:
        for f in m.flags:
            if f not in flags:
                flags.append(f)

    # --- 归属与决策 ---
    if len(in_scope) >= 2:
        decision = Decision.CONFLICT_HOLD
        region = Region.UNKNOWN
        review_reasons.append(
            "跨区撞单：同一条线索命中多个大区 -> " + "/".join(str(r) for r in in_scope)
        )
    elif len(in_scope) == 1:
        region = in_scope[0]
        decision = _single_region_decision(cluster, members)
    else:
        region = cluster.regions[0] if cluster.regions else Region.UNKNOWN
        decision = Decision.MANUAL_REVIEW
        if region is Region.UNKNOWN:
            review_reasons.append("地域缺失，无法归属大区")
        else:
            review_reasons.append(f"地域落在本次覆盖范围之外（{region}），无法分配")

    if cluster.confidence is Confidence.NEEDS_HUMAN and decision in (
        Decision.NEW,
        Decision.AUTO_MERGED,
    ):
        decision = Decision.MANUAL_REVIEW

    # --- 字段级择优 ---
    ordered = sorted(
        members,
        key=lambda m: (SOURCE_PRIORITY.get(m.raw.source, 9), -m.raw.row_no),
    )
    fields: dict[str, str] = {}
    field_sources: dict[str, str] = {}

    phone_member = next((m for m in ordered if m.phone_valid and m.phone), None)
    if phone_member:
        fields["phone"] = phone_member.phone or ""
        field_sources["phone"] = phone_member.row_id
    else:
        fields["phone"] = next((m.phone_raw for m in ordered if m.phone_raw), "")
        field_sources["phone"] = next(
            (m.row_id for m in ordered if m.phone_raw), ""
        )

    company_member = max(
        (m for m in ordered if m.company_raw),
        key=lambda m: len(m.company_raw),
        default=None,
    )
    fields["company"] = company_member.company_raw if company_member else ""
    field_sources["company"] = company_member.row_id if company_member else ""

    for key in ("name", "province", "city"):
        chosen = next((m for m in ordered if m.canonical.get(key)), None)
        fields[key] = chosen.canonical.get(key, "") if chosen else ""
        field_sources[key] = chosen.row_id if chosen else ""

    extras: list[str] = []
    for m in ordered:
        extra = m.canonical.get("extra", "")
        if extra and extra not in extras:
            extras.append(extra)
    fields["extra"] = " | ".join(extras)

    candidates = find_related_candidates(cluster, all_clusters)

    return MasterLead(
        cluster_id=cluster.cluster_id,
        decision=decision,
        rule=cluster.rule,
        confidence=cluster.confidence,
        region=region,
        fields=fields,
        field_sources=field_sources,
        member_ids=cluster.member_ids,
        source_files=sorted({m.raw.source_file for m in members}),
        regions=[str(r) for r in cluster.regions],
        flags=flags,
        review_reasons=review_reasons,
        candidates=candidates,
    )


def _single_region_decision(cluster: Cluster, members: list[NormalizedLead]) -> Decision:
    if cluster.confidence is Confidence.NEEDS_HUMAN:
        return Decision.MANUAL_REVIEW
    if cluster.rule in (Rule.R0_NO_KEY, Rule.R3_SHORTNAME_ONLY):
        return Decision.MANUAL_REVIEW
    if len(members) > 1:
        return Decision.AUTO_MERGED
    return Decision.NEW


# --------------------------------------------------------------------------
# 分配
# --------------------------------------------------------------------------
def assign_masters(
    masters: list[MasterLead],
    reps_by_region: dict[str, list[Any]],
    strategy_name: str,
    ledger: Ledger,
) -> tuple[list[Assignment], list[dict[str, str]]]:
    strategy = STRATEGIES[strategy_name]
    assignments: list[Assignment] = []
    unassigned: list[dict[str, str]] = []

    for master in masters:
        if master.decision not in (Decision.NEW, Decision.AUTO_MERGED):
            unassigned.append(
                {
                    "cluster_id": master.cluster_id,
                    "region": str(master.region),
                    "reason": f"决策为 {master.decision}，按规则不进入分配",
                }
            )
            continue
        if master.region not in IN_SCOPE_REGIONS:
            unassigned.append(
                {
                    "cluster_id": master.cluster_id,
                    "region": str(master.region),
                    "reason": "地域不属于华东/华南/华北",
                }
            )
            continue

        region = str(master.region)
        reused = ledger.existing(master.cluster_id)
        if reused:
            assignments.append(
                Assignment(
                    cluster_id=master.cluster_id,
                    region=master.region,
                    rep=reused,
                    strategy=strategy_name,
                    reason="沿用上一次运行的分配结果（幂等，未改派）",
                )
            )
            continue

        rep = strategy.pick(region, reps_by_region.get(region, []), ledger)
        if rep is None:
            unassigned.append(
                {
                    "cluster_id": master.cluster_id,
                    "region": region,
                    "reason": f"{region} 没有配置销售，待大区经理补名单",
                }
            )
            continue

        ledger.record(master.cluster_id, rep.name)
        ledger.history.append(
            {
                "cluster_id": master.cluster_id,
                "region": region,
                "rep": rep.name,
                "strategy": strategy_name,
            }
        )
        assignments.append(
            Assignment(
                cluster_id=master.cluster_id,
                region=master.region,
                rep=rep.name,
                strategy=strategy_name,
                reason=f"{strategy_name} 现场判定",
            )
        )
    return assignments, unassigned


# --------------------------------------------------------------------------
# 产出
# --------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_csv(path: Path, header: list[str], rows: Iterable[list[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def prepare_out_dir(out_dir: Path) -> None:
    """只清理带我们自己标记文件的目录，避免误删别人的数据。"""
    if out_dir.exists() and any(out_dir.iterdir()):
        if not (out_dir / OUT_MARKER).exists():
            raise RuntimeError(
                f"输出目录 {out_dir} 非空且没有 {OUT_MARKER} 标记，拒绝清理。请换目录或手工确认。"
            )
        for child in out_dir.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / OUT_MARKER).write_text("lead-router demo artifacts\n", encoding="utf-8")


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def run(
    config_path: Path,
    out_dir: Path,
    *,
    demo_assumptions: bool = False,
    strategy_override: Optional[str] = None,
    reset_state: bool = False,
    state_path: Optional[Path] = None,
) -> dict[str, Any]:
    started = datetime.now()
    base_dir = config_path.parent.parent
    cfg = load_config(config_path)

    slots, assumptions, missing = resolve_slots(cfg, demo_assumptions)

    strategy_name = strategy_override or slots["assignment_strategy"]
    if strategy_name not in STRATEGIES:
        raise ValueError(
            f"未知分配策略 {strategy_name}，可选：{', '.join(sorted(STRATEGIES))}"
        )
    if strategy_override:
        assumptions.append(
            {
                "slot": "assignment_strategy",
                "value": strategy_override,
                "source": "命令行 --strategy 覆盖（仅本次运行）",
            }
        )

    # 安全闸门 1：存量数据就地清洗是不可逆动作，本工具不代做
    if slots["legacy_cleanup"] not in ("profile_only",):
        raise ConfigUnresolved(
            f"legacy_cleanup = {slots['legacy_cleanup']}：存量数据就地清洗不可逆，"
            "需要先备份、再经业务签字确认；本流程只接受 profile_only（只读体检）。"
        )

    # 安全闸门 2：跨区仲裁只有"挂起"是可实现的，其余口径缺少判定依据
    if slots["cross_region_arbitration"] != "hold":
        raise ConfigUnresolved(
            f"cross_region_arbitration = {slots['cross_region_arbitration']}：暂无可用实现。"
            "要自动仲裁，必须先定下依据字段（首次触达时间 / 线索归属凭证 / 客户规模优先级），"
            "当前只支持 hold（挂起并转人工仲裁）。"
        )

    router = RegionRouter(cfg.get("routing", {}))
    loaded = load_sources(cfg.get("sources", {}), base_dir)

    warnings: list[str] = []
    for source in loaded:
        warnings.extend(source.warnings)

    leads = normalize_all(loaded, router)
    clusters = build_clusters(leads, cfg.get("dedup", {}), slots["shortname_no_phone"])
    masters = [build_master(c, clusters) for c in clusters]

    reps_by_region = build_reps(cfg.get("reps", []))

    out_dir = out_dir.resolve()
    prepare_out_dir(out_dir)
    # 落账表放在项目 state/ 下，不随 out 目录重建而丢失：
    # 这是"重跑不会改派"的幂等保证。
    ledger_path = state_path or (base_dir / "state" / "assignment_ledger.json")
    ledger = Ledger.load(ledger_path)
    if reset_state:
        ledger = Ledger(ledger_path)

    assignments, unassigned = assign_masters(masters, reps_by_region, strategy_name, ledger)
    ledger.save()

    assignment_by_cluster = {a.cluster_id: a for a in assignments}
    crm_mode = slots["crm_write_api"]
    crm_path = out_dir / "crm_payload.ndjson"
    with make_writer(crm_mode, crm_path) as writer:
        for master in masters:
            if master.decision in (Decision.NEW, Decision.AUTO_MERGED):
                writer.write(master, assignment_by_cluster.get(master.cluster_id))
        crm_count = writer.count

    # ---- dedup_report.csv ----
    _write_csv(
        out_dir / "dedup_report.csv",
        [
            "cluster_id", "decision", "rule", "confidence", "region", "company",
            "phone", "name", "province", "city", "member_count", "member_rows",
            "source_files", "flags", "reasons", "candidates",
        ],
        [
            [
                m.cluster_id, str(m.decision), str(m.rule), str(m.confidence), str(m.region),
                m.fields.get("company", ""), m.fields.get("phone", ""), m.fields.get("name", ""),
                m.fields.get("province", ""), m.fields.get("city", ""),
                len(m.member_ids), " ".join(m.member_ids), " ".join(m.source_files),
                " ".join(m.flags), " / ".join(m.review_reasons),
                json.dumps(m.candidates, ensure_ascii=False),
            ]
            for m in masters
        ],
    )

    # ---- review_queue.csv ----
    _write_csv(
        out_dir / "review_queue.csv",
        ["cluster_id", "company", "phone", "region", "rule", "reason", "candidates", "member_rows"],
        [
            [
                m.cluster_id, m.fields.get("company", ""), m.fields.get("phone", ""),
                str(m.region), str(m.rule), " / ".join(m.review_reasons),
                json.dumps(m.candidates, ensure_ascii=False), " ".join(m.member_ids),
            ]
            for m in masters
            if m.decision is Decision.MANUAL_REVIEW
        ],
    )

    # ---- conflict_queue.csv ----
    _write_csv(
        out_dir / "conflict_queue.csv",
        ["cluster_id", "group_customer", "company", "regions", "member_rows", "reason", "arbitration"],
        [
            [
                m.cluster_id,
                "是" if "GROUP" in m.flags else "否",
                m.fields.get("company", ""),
                "/".join(m.regions),
                " ".join(m.member_ids),
                " / ".join(m.review_reasons),
                "待仲裁（口径未拍板，本次不自动判给任何大区）",
            ]
            for m in masters
            if m.decision is Decision.CONFLICT_HOLD
        ],
    )

    # ---- assignment.csv ----
    _write_csv(
        out_dir / "assignment.csv",
        ["cluster_id", "region", "rep", "strategy", "company", "phone", "reason"],
        [
            [
                a.cluster_id, str(a.region), a.rep, a.strategy,
                next((m.fields.get("company", "") for m in masters if m.cluster_id == a.cluster_id), ""),
                next((m.fields.get("phone", "") for m in masters if m.cluster_id == a.cluster_id), ""),
                a.reason,
            ]
            for a in assignments
        ],
    )

    counts = {
        "raw_rows": len(leads),
        "clusters": len(masters),
        "auto_merged": sum(1 for m in masters if m.decision is Decision.AUTO_MERGED),
        "new": sum(1 for m in masters if m.decision is Decision.NEW),
        "manual_review": sum(1 for m in masters if m.decision is Decision.MANUAL_REVIEW),
        "conflict_hold": sum(1 for m in masters if m.decision is Decision.CONFLICT_HOLD),
        "assigned": len(assignments),
        "unassigned": len(unassigned),
        "crm_payloads": crm_count,
        "merged_rows_saved": len(leads) - len(masters),
    }

    manifest = RunManifest(
        run_id=started.strftime("%Y%m%d-%H%M%S"),
        started_at=started.isoformat(timespec="seconds"),
        finished_at=datetime.now().isoformat(timespec="seconds"),
        config_path=str(config_path),
        config_sha256=_sha256(config_path),
        input_files=[
            {"path": str(s.spec.path), "sha256": _sha256(s.spec.path), "rows": str(len(s.leads))}
            for s in loaded
        ],
        assumptions_used=assumptions,
        unresolved_slots=missing,
        strategy=strategy_name,
        counts=counts,
        warnings=warnings + [f"地域口径未确认：{u}" for u in router.unconfirmed_matches],
        crm_mode=crm_mode,
    )
    (out_dir / "run_manifest.json").write_text(
        json.dumps(manifest_to_dict(manifest), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = render_summary(manifest, masters, assignments, unassigned)
    (out_dir / "summary.txt").write_text(summary, encoding="utf-8")

    return {
        "manifest": manifest_to_dict(manifest),
        "masters": masters,
        "clusters": clusters,
        "assignments": assignments,
        "unassigned": unassigned,
        "summary": summary,
        "out_dir": str(out_dir),
    }


def manifest_to_dict(manifest: RunManifest) -> dict[str, Any]:
    return {
        "run_id": manifest.run_id,
        "started_at": manifest.started_at,
        "finished_at": manifest.finished_at,
        "config_path": manifest.config_path,
        "config_sha256": manifest.config_sha256,
        "input_files": manifest.input_files,
        "assumptions_used": manifest.assumptions_used,
        "unresolved_slots": manifest.unresolved_slots,
        "strategy": manifest.strategy,
        "counts": manifest.counts,
        "warnings": manifest.warnings,
        "crm_mode": manifest.crm_mode,
    }


def render_summary(
    manifest: RunManifest,
    masters: list[MasterLead],
    assignments: list[Assignment],
    unassigned: list[dict[str, str]],
) -> str:
    c = manifest.counts
    lines: list[str] = []
    lines.append("=" * 68)
    lines.append("销售线索去重与分配 · 运行摘要")
    lines.append("=" * 68)
    lines.append(f"运行编号      : {manifest.run_id}")
    lines.append(f"分配策略      : {manifest.strategy}")
    lines.append(f"CRM 写入模式  : {manifest.crm_mode}（未调用正式接口）")
    lines.append("")
    lines.append(f"原始行        : {c['raw_rows']}")
    lines.append(f"判重后线索    : {c['clusters']}（合并掉 {c['merged_rows_saved']} 行重复）")
    lines.append(f"  自动合并    : {c['auto_merged']}")
    lines.append(f"  新增        : {c['new']}")
    lines.append(f"  转人工复核  : {c['manual_review']}")
    lines.append(f"  跨区待仲裁  : {c['conflict_hold']}")
    lines.append("")
    lines.append(f"已分配        : {c['assigned']}")
    lines.append(f"未进入分配    : {c['unassigned']}（转人工/待仲裁/地域不覆盖）")
    lines.append(f"待写入 CRM    : {c['crm_payloads']} 条（dry-run，未调用正式接口）")

    if assignments:
        lines.append("")
        lines.append("-- 分配明细 --")
        region_company = {m.cluster_id: m.fields.get("company", "") for m in masters}
        for a in assignments:
            lines.append(
                f"  {a.cluster_id}  {a.region}  ->  {a.rep:<10} {region_company.get(a.cluster_id, '')}"
            )

    conflicts = [m for m in masters if m.decision is Decision.CONFLICT_HOLD]
    if conflicts:
        lines.append("")
        lines.append("-- 跨区待仲裁 --")
        for m in conflicts:
            lines.append(f"  {m.cluster_id}  {m.fields.get('company', '')}  成员：{' '.join(m.member_ids)}")

    reviews = [m for m in masters if m.decision is Decision.MANUAL_REVIEW]
    if reviews:
        lines.append("")
        lines.append("-- 转人工复核 --")
        for m in reviews:
            lines.append(f"  {m.cluster_id}  {m.fields.get('company', '')}  | {' / '.join(m.review_reasons)}")
            for cand in m.candidates:
                lines.append(
                    f"      候选：{cand['candidate_cluster']} {cand['candidate_company']} ({cand['candidate_phone']})"
                )

    other_unassigned = [
        item for item in unassigned if "按规则不进入分配" not in item["reason"]
    ]
    if other_unassigned:
        lines.append("")
        lines.append("-- 其他未分配原因 --")
        for item in other_unassigned:
            lines.append(f"  {item['cluster_id']}  {item['reason']}")

    if manifest.assumptions_used:
        lines.append("")
        lines.append("-- 本次用到的临时假设（非业务口径）--")
        for a in manifest.assumptions_used:
            lines.append(f"  {a['slot']} = {a['value']}   <- {a['source']}")
    if manifest.unresolved_slots:
        lines.append("")
        lines.append(f"-- 仍空着的槽位：{', '.join(manifest.unresolved_slots)}")

    lines.append("")
    lines.append(f"配置文件：{manifest.config_path}")
    lines.append("=" * 68)
    return "\n".join(lines)
