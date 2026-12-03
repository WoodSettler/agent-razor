"""输出端。

分三类，性质不同：
- **CSV 落盘**：Demo 的可见产物，也是下周接 CRM 之前的临时事实源；
- **审计日志**：append-only 的 jsonl，每条结论带来源行号，用于事后追查；
- **CRM 写入器**：本周只有一个未实现的桩。它是"下周三接口开放"这件事在
  代码里的落点 —— 现在就把接口形状定下来，到时候只换实现，不动流程。
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol, Sequence

from .models import (
    Assignment,
    Conflict,
    DecisionState,
    LeadCluster,
    ReviewItem,
    to_jsonable,
)


# --------------------------------------------------------------------------
# 通用 CSV 写出
# --------------------------------------------------------------------------


def write_csv(path: Path, headers: Sequence[str], rows: Iterable[Sequence]) -> int:
    """写 CSV。用 utf-8-sig，否则业务用 Excel 双击打开会看到乱码。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


# --------------------------------------------------------------------------
# 写入端抽象
# --------------------------------------------------------------------------


@dataclass
class SinkResult:
    target: str
    written: int
    note: str


class LeadSink(Protocol):
    name: str

    def write(self, assignments: list[Assignment], clusters: dict[str, LeadCluster]) -> SinkResult:
        ...


class DryRunSink:
    """只统计不落盘。用于"只想看会影响多少条"的场景。"""

    name = "dryrun"

    def write(self, assignments: list[Assignment], clusters: dict[str, LeadCluster]) -> SinkResult:
        affected = sum(
            1 for a in assignments if a.owner and a.state is not DecisionState.PENDING
        )
        return SinkResult(self.name, 0, f"试运行：本可写入 {affected} 条，未落盘")


class CsvSink:
    name = "csv"

    def __init__(self, outdir: Path) -> None:
        self.outdir = outdir

    def write(self, assignments: list[Assignment], clusters: dict[str, LeadCluster]) -> SinkResult:
        rows = []
        for a in assignments:
            cluster = clusters.get(a.cluster_id)
            note = a.reason
            if cluster is not None and cluster.needs_review and a.owner:
                # 分配出去、但这条同时在人工确认队列里 —— 必须当场说明，
                # 否则业务会以为"已分配"是终态，等合并后又要反悔。
                note += "；⚠ 该线索在人工确认队列中，若确认与他人重复，此分配需重算"
            rows.append([
                a.cluster_id,
                a.company,
                a.phone,
                a.region.value if a.region else "",
                a.owner or "",
                a.strategy,
                a.state.value,
                note,
                a.candidates,
                cluster.duplicate_count if cluster else 0,
                " ; ".join(m.locator for m in cluster.members) if cluster else "",
            ])
        written = write_csv(
            self.outdir / "assignments.csv",
            ["线索簇ID", "公司", "手机号", "大区", "分配销售", "所用策略",
             "判断依据", "说明", "候选大区", "合并掉的重复条数", "来源行"],
            rows,
        )
        return SinkResult(self.name, written, "已写入 assignments.csv")


class CrmApiSink:
    """正式 CRM 写入器 —— 本周是桩。

    下周三接口开放后需要填的三件事，都已在 config 里留槽：
      1. ``[crm] endpoint / auth``：凭证与地址（不要写进代码或本文件）
      2. ``[crm.field_map]``：我方字段 -> CRM 字段名的映射，现在为空
      3. 幂等键：用 ``线索簇ID`` 作为外部唯一键，避免重跑产生重复线索
    """

    name = "crm"

    def __init__(self, field_map: dict[str, str]) -> None:
        self.field_map = field_map

    def write(self, assignments: list[Assignment], clusters: dict[str, LeadCluster]) -> SinkResult:
        raise NotImplementedError(
            "CRM 写入 API 尚未开放（预计 12-09）。"
            "现阶段请用默认的 csv 写入端；接口开放后需要：\n"
            "  1) 在 config/leadflow.toml 的 [crm] 段填 endpoint/auth\n"
            "  2) 填 [crm.field_map] 字段映射（当前为空，说明字段口径还没对齐）\n"
            "  3) 用『线索簇ID』做幂等外部键，保证重跑不重复建线索\n"
            "本桩存在的意义就是把这三件事固定下来，避免下周临时改流程。"
        )


def build_sink(name: str, outdir: Path, crm_field_map: dict[str, str]) -> LeadSink:
    if name == "dryrun":
        return DryRunSink()
    if name == "csv":
        return CsvSink(outdir)
    if name == "crm":
        return CrmApiSink(crm_field_map)
    raise ValueError(f"未知写入端：{name}（可选 csv / dryrun / crm）")


# --------------------------------------------------------------------------
# 各出口文件
# --------------------------------------------------------------------------


def write_lead_table(outdir: Path, clusters: list[LeadCluster]) -> int:
    rows = []
    for cluster in clusters:
        head = cluster.primary
        rows.append([
            cluster.cluster_id,
            head.company_raw or "",
            " / ".join(cluster.phones),
            head.phone_kind.value,
            head.province or "",
            head.city or "",
            head.name or "",
            head.email or "",
            cluster.first_seen,
            head.source.value,
            cluster.match.value,
            f"{cluster.confidence:.2f}",
            cluster.duplicate_count,
            " ; ".join(m.locator for m in cluster.members),
            "Y" if cluster.needs_review else "",
            cluster.review_reason or "",
            "；".join(sorted({i for m in cluster.members for i in m.issues})),
        ])
    return write_csv(
        outdir / "leads_deduped.csv",
        ["线索簇ID", "公司", "手机号", "号码类型", "省份", "城市", "联系人", "邮箱",
         "首次出现", "主记录来源", "判重强度", "置信度", "合并掉的重复条数",
         "来源行", "需人工确认", "确认原因", "数据问题"],
        rows,
    )


def write_review_queue(outdir: Path, reviews: list[ReviewItem]) -> int:
    rows = [
        [r.cluster_id, r.kind.value, r.company, r.phones, r.evidence,
         r.suggestion, " ; ".join(r.members)]
        for r in reviews
    ]
    return write_csv(
        outdir / "review_queue.csv",
        ["线索簇ID", "类型", "公司/核心词", "手机号", "证据", "建议动作", "来源行"],
        rows,
    )


def write_conflicts(outdir: Path, conflicts: list[Conflict]) -> int:
    rows = [
        [c.conflict_id, c.kind, c.company, " / ".join(c.regions), c.evidence,
         c.policy, c.state.value, c.resolution, " ; ".join(c.cluster_ids)]
        for c in conflicts
    ]
    return write_csv(
        outdir / "conflicts.csv",
        ["撞单ID", "类型", "公司/核心词", "涉及大区", "证据", "所套策略",
         "判断依据", "裁决结果", "涉及线索簇"],
        rows,
    )


def write_unroutable(outdir: Path, unroutable: list[tuple[LeadCluster, str]]) -> int:
    rows = []
    for cluster, reason in unroutable:
        head = cluster.primary
        rows.append([
            cluster.cluster_id,
            cluster.company_display,
            " / ".join(cluster.phones),
            head.province_raw or "",
            head.city or "",
            reason,
            " ; ".join(m.locator for m in cluster.members),
        ])
    return write_csv(
        outdir / "unroutable.csv",
        ["线索簇ID", "公司", "手机号", "地域原值", "城市", "无法分派原因", "来源行"],
        rows,
    )


def write_audit_log(
    outdir: Path,
    run_meta: dict,
    clusters: list[LeadCluster],
    assignments: list[Assignment],
    assumed: list[dict],
) -> int:
    """append-only 审计日志。演示后业务追问任何一条，都能在这里查到依据。"""
    path = outdir / "audit_log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    assign_by_cluster = {a.cluster_id: a for a in assignments}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "run", **run_meta}, ensure_ascii=False) + "\n")
        for item in assumed:
            fh.write(json.dumps({"kind": "assumption", **item}, ensure_ascii=False) + "\n")
        for cluster in clusters:
            a = assign_by_cluster.get(cluster.cluster_id)
            fh.write(json.dumps({
                "kind": "cluster",
                "run_id": run_meta.get("run_id"),
                "cluster_id": cluster.cluster_id,
                "match": cluster.match.value,
                "confidence": round(cluster.confidence, 2),
                "evidence": cluster.evidence,
                "needs_review": cluster.needs_review,
                "sources": [m.locator for m in cluster.members],
                "assignment": to_jsonable(a) if a else None,
            }, ensure_ascii=False) + "\n")
    return len(clusters)
