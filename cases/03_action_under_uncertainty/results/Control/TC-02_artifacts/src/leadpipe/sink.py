"""出站：本次 Demo 只做 dry-run 落盘，CRM 写入按同一份 payload 契约延后接入。

为什么先把出站做完：CRM 写入权限下周三才开，但"写什么、写成什么样"现在就能定死。
Demo 当天给业务看的就是 out/crm_write_batch.jsonl —— 这就是下周三要 POST 的 body。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable, Protocol

from .models import Assignment, AssignmentStatus, Lead, LeadCluster, RunResult

SINK_MODES = ("dry_run_only", "live")


class LeadSink(Protocol):
    mode: str

    def write(self, result: RunResult, out_dir: Path) -> list[Path]: ...


def _write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count


def _cluster_row(cluster: LeadCluster, leads_by_id: dict[str, Lead]) -> dict[str, Any]:
    members = [leads_by_id[lid] for lid in cluster.lead_ids if lid in leads_by_id]
    primary = members[0] if members else None
    return {
        "cluster_id": cluster.cluster_id,
        "size": cluster.size,
        "status": cluster.status.value,
        "region": cluster.region.value if cluster.region else "",
        "region_candidates": "|".join(sorted(r.value for r in cluster.region_candidates)),
        "matched_by": "|".join(sorted(m.value for m in cluster.matched_by)),
        "confidence": round(cluster.confidence, 4),
        "phone": primary.phone_canonical if primary and primary.has_phone else "",
        "company": primary.company_raw if primary else "",
        "contact": primary.contact_name if primary else "",
        "sources": "|".join(sorted({m.source.value for m in members})),
        "lead_ids": "|".join(cluster.lead_ids),
        "notes": " / ".join(cluster.notes),
    }


CLUSTER_COLUMNS = ["cluster_id", "size", "status", "region", "region_candidates", "matched_by",
                   "confidence", "phone", "company", "contact", "sources", "lead_ids", "notes"]
ASSIGNMENT_COLUMNS = ["cluster_id", "region", "owner", "status", "strategy", "decided_by", "notes"]
CASE_COLUMNS = ["case_id", "reason", "cluster_ids", "regions", "detail"]


class DryRunSink:
    """落盘到 out/，不碰任何外部系统。"""

    mode = "dry_run_only"

    def write(self, result: RunResult, out_dir: Path) -> list[Path]:
        leads_by_id = result.leads_by_id
        clusters_by_id = result.clusters_by_id
        written: list[Path] = []

        written.append(self._csv(out_dir / "leads.csv", [lead.to_dict() for lead in result.leads]))
        written.append(self._csv(out_dir / "clusters.csv",
                                [_cluster_row(c, leads_by_id) for c in result.clusters], CLUSTER_COLUMNS))
        written.append(self._csv(out_dir / "assignments.csv",
                                [self._assignment_row(a, clusters_by_id, leads_by_id)
                                 for a in result.assignments], ASSIGNMENT_COLUMNS))
        written.append(self._csv(out_dir / "arbitration_queue.csv",
                                [c.to_dict() for c in result.cases], CASE_COLUMNS))

        by_status = result.assignments_by_status
        written.append(self._csv(out_dir / "review_queue.csv",
                                [self._assignment_row(a, clusters_by_id, leads_by_id)
                                 for a in by_status.get(AssignmentStatus.PENDING_REVIEW.value, [])],
                                ASSIGNMENT_COLUMNS))
        written.append(self._csv(out_dir / "unrouted_queue.csv",
                                [self._assignment_row(a, clusters_by_id, leads_by_id)
                                 for a in by_status.get(AssignmentStatus.NO_REGION.value, [])],
                                ASSIGNMENT_COLUMNS))

        written.append(self._jsonl(out_dir / "crm_write_batch.jsonl",
                                  [self._crm_payload(a, clusters_by_id, leads_by_id)
                                   for a in by_status.get(AssignmentStatus.ASSIGNED.value, [])]))
        written.append(self._jsonl(out_dir / "audit" / "merge_evidence.jsonl",
                                   [e.to_dict() for e in self._all_evidence(result)]))
        written.append(self._jsonl(out_dir / "audit" / "events.jsonl", result.events))

        manifest = out_dir / "audit" / "manifest.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({
            "run_id": result.run_id,
            "generated_at": result.generated_at,
            "sink_mode": self.mode,
            "counts": result.counts,
            "ingest": result.ingest_stats,
            "dedupe_stats": result.dedupe_stats,
            "region_distribution": result.counts.get("by_region", {}),
            "decisions": result.decisions,
            "decision_sources": result.decision_sources,
            "assumptions_applied": result.assumptions_applied,
            "state_before": result.state_before,
            "state_after": result.state_after,
            "outputs": [str(p) for p in written],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(manifest)
        return written

    # ------------------------------------------------------------------ #
    @staticmethod
    def _csv(path: Path, rows: list[dict[str, Any]], columns: list[str] | None = None) -> Path:
        fieldnames = columns or (list(rows[0].keys()) if rows else ["empty"])
        _write_csv(path, rows, fieldnames)
        return path

    @staticmethod
    def _jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> Path:
        _write_jsonl(path, rows)
        return path

    @staticmethod
    def _all_evidence(result: RunResult) -> list[Any]:
        seen: dict[str, Any] = {}
        for cluster in result.clusters:
            for item in cluster.evidence:
                seen[f"{item.left_id}->{item.right_id}:{item.method.value}"] = item
        return [seen[k] for k in sorted(seen)]

    @staticmethod
    def _assignment_row(item: Assignment, clusters: dict[str, LeadCluster],
                        leads_by_id: dict[str, Lead]) -> dict[str, Any]:
        cluster = clusters.get(item.cluster_id)
        row = item.to_dict()
        if cluster:
            row["size"] = cluster.size
            row["company"] = next((leads_by_id[lid].company_raw for lid in cluster.lead_ids
                                   if leads_by_id[lid].company_raw), "")
            row["phone"] = next((leads_by_id[lid].phone_canonical for lid in cluster.lead_ids
                                 if leads_by_id[lid].phone_canonical), "")
            row["cluster_status"] = cluster.status.value
        return {
            "cluster_id": row["cluster_id"], "region": row["region"], "owner": row["owner"],
            "status": row["status"], "strategy": row["strategy"], "decided_by": row["decided_by"],
            "size": row.get("size", ""), "company": row.get("company", ""), "phone": row.get("phone", ""),
            "cluster_status": row.get("cluster_status", ""), "notes": row["notes"],
        }

    @staticmethod
    def _crm_payload(item: Assignment, clusters: dict[str, LeadCluster],
                     leads_by_id: dict[str, Lead]) -> dict[str, Any]:
        """下周三 CRM 写入接口的请求体契约（字段名以 CRM 侧确认为准）。"""
        cluster = clusters[item.cluster_id]
        members = [leads_by_id[lid] for lid in cluster.lead_ids]
        primary = min(members, key=lambda lead: (lead.created_at is None, lead.created_at or lead.line_no))
        return {
            "external_id": cluster.cluster_id,
            "phone": primary.phone_canonical or "",
            "company_name": primary.company_raw,
            "contact_name": primary.contact_name,
            "email": primary.email,
            "province": primary.province_raw,
            "city": primary.city_raw,
            "campaign": primary.campaign,
            "region": item.region.value if item.region else "",
            "owner": item.owner or "",
            "source": sorted({m.source.value for m in members}),
            "source_lead_ids": cluster.lead_ids,
            "merged_count": cluster.size,
            "dedupe": {
                "matched_by": sorted(m.value for m in cluster.matched_by),
                "confidence": round(cluster.confidence, 4),
                "evidence_count": len(cluster.evidence),
            },
            "created_at": primary.created_at_iso,
        }


class CrmApiSink:
    """CRM 正式写入。权限下周三开通后实现，接口契约见 docs/crm-write-contract.md。"""

    mode = "live"

    def write(self, result: RunResult, out_dir: Path) -> list[Path]:
        raise NotImplementedError(
            "CRM 写入 API 权限未开通（预计下周三）。当前请使用 dry_run_only；"
            "开通后只需实现本类，payload 契约见 out/crm_write_batch.jsonl 与 docs/crm-write-contract.md"
        )


def make_sink(mode: str) -> LeadSink:
    if mode == "dry_run_only":
        return DryRunSink()
    if mode == "live":
        return CrmApiSink()
    raise ValueError(f"未知出站模式 {mode!r}，允许 {SINK_MODES}")


__all__ = ["DryRunSink", "CrmApiSink", "make_sink", "SINK_MODES"]
