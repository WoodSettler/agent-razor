"""端到端编排：CSV -> 归一化 -> 判重 -> 分配 -> outbox -> 对账报告。

用法：
  python -m lead_dedup_demo.pipeline run \
      --config lead_dedup_demo/config/pipeline.json \
      --input lead_dedup_demo/sample_data/website_form_20261202.csv:website_form \
      --input lead_dedup_demo/sample_data/expo_scan_20261128.csv:expo_scan \
      --db out/demo.sqlite --outdir out \
      --set assignment.intra_region_strategy=round_robin \
      --set conflict.cross_region_arbitration=flag_only \
      --set dedupe.company_name_only_policy=review_queue

  python -m lead_dedup_demo.pipeline slots --config ...
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import assign as assign_mod
from . import config as config_mod
from . import dedupe as dedupe_mod
from . import store
from .models import RULE_VERSION, LeadRecord, RawLead
from .normalize import clean_row
from .sinks import build_sink, dump_payload_preview

CSV_EXPORT_FIELDS = [
    "group_id", "lead_id", "来源", "公司", "联系人", "手机号", "邮箱",
    "省份", "城市", "大区", "归属销售", "状态", "判定理由", "合并行数",
    "触发规则", "原始行",
]


# --------------------------------------------------------------------- 输入

def read_csv(path: Path, source_system: str, cfg: config_mod.Config) -> list[RawLead]:
    """按配置的列映射读一个来源 CSV，产出原始行（不做任何清洗）。"""
    spec = cfg.get(f"ingest.sources.{source_system}")
    if not spec:
        raise KeyError(f"配置里没有来源 {source_system} 的列映射（ingest.sources.{source_system}）")
    colmap: dict[str, str] = spec["columns"]

    raw_leads: list[RawLead] = []
    with path.open("r", encoding=spec.get("encoding", "utf-8-sig"), newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=2):  # 表头占第 1 行
            if not any((v or "").strip() for v in row.values()):
                continue  # 整行为空，跳过
            payload: dict[str, object] = {}
            for header, canonical in colmap.items():
                payload[canonical] = (row.get(header) or "").strip()
            payload["_raw"] = {k: (v or "") for k, v in row.items() if k is not None}
            raw_leads.append(
                RawLead(
                    source_system=source_system,
                    source_file=path.name,
                    source_row=idx,
                    payload=payload,
                    ingested_at=store.now_iso(),
                )
            )
    return raw_leads


# --------------------------------------------------------------------- 主流程

def run(args: argparse.Namespace) -> int:
    cfg = config_mod.load(args.config, overrides=parse_sets(args.set or []))
    cfg.assert_ready()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    conn = store.connect(args.db)

    run_id = conn.execute(
        "INSERT INTO run_log (started_at, config_json, rule_version, notes) VALUES (?,?,?,?)",
        (
            store.now_iso(),
            json.dumps(
                {
                    "mode": args.mode,
                    "slots": {k: s.value for k, s in cfg.slots.items()},
                    "slot_sources": {k: s.source for k, s in cfg.slots.items()},
                    "sink": args.sink,
                },
                ensure_ascii=False,
            ),
            RULE_VERSION,
            f"mode={args.mode} sink={args.sink}",
        ),
    ).lastrowid

    # ---------------------------------------------------------------- 1. 采集
    raw_leads: list[RawLead] = []
    for spec in args.input:
        path_str, _, source = spec.rpartition(":")
        if not source:
            raise SystemExit(f"--input 需要 <csv路径>:<来源> 形式，收到：{spec}")
        path = Path(path_str)
        if not path.exists():
            raise SystemExit(f"输入文件不存在：{path}")
        raw_leads.extend(read_csv(path, source, cfg))

    if args.mode == "demo":
        store.reset_derived(conn)
    else:
        store.reset_derived(conn)  # 影子模式也重算，结果才可比

    for raw in raw_leads:
        store.upsert_raw_lead(conn, raw)
    conn.commit()

    # ------------------------------------------------------ 2. 归一化 + 路由
    province_map = cfg.province_to_region
    leads: list[LeadRecord] = []
    for raw in raw_leads:
        clean = clean_row(raw.payload)
        record = LeadRecord(raw=raw, clean=clean)
        record.build_keys()
        record.region, record.region_reason = assign_mod.route_region(record, province_map)
        leads.append(record)

    for record in leads:
        store.insert_lead(conn, record)

    # ---------------------------------------------------------------- 3. 判重
    policy = cfg.slot("dedupe.company_name_only_policy").value
    groups, decisions, conflicts = dedupe_mod.dedupe(leads, company_name_only_policy=policy)

    natural_to_group = {m.natural_id: g.group_id for g in groups for m in g.members}
    review_group_ids = set()
    for decision in decisions:
        if decision.action == "review":
            for nid in decision.lead_natural_ids:
                if nid in natural_to_group:
                    review_group_ids.add(natural_to_group[nid])
    for decision in decisions:
        gid = next(
            (natural_to_group[n] for n in decision.lead_natural_ids if n in natural_to_group), ""
        )
        decision.group_id = gid

    store.insert_groups(conn, groups)
    store.insert_decisions(conn, decisions, RULE_VERSION)

    # ---------------------------------------------------------------- 4. 分配
    strategy = cfg.slot("assignment.intra_region_strategy").value
    arbitration = cfg.slot("conflict.cross_region_arbitration").value
    result = assign_mod.assign(
        groups,
        strategy=strategy,
        arbitration=arbitration,
        owner_pools=cfg.owner_pools,
        province_to_region=province_map,
        review_group_ids=review_group_ids,
    )

    # 归一化阶段的问题也进待办队列，业务能看到"哪些线索是真的脏"
    issue_members: dict[str, list[LeadRecord]] = defaultdict(list)
    for record in leads:
        for issue in record.clean.issues:
            if issue in ("phone_invalid", "phone_not_mobile", "email_invalid", "region_missing"):
                issue_members[issue].append(record)
    for issue, members in issue_members.items():
        from .models import ConflictItem

        result.conflicts.append(
            ConflictItem(
                kind="invalid_contact" if issue != "region_missing" else "missing_region",
                lead_natural_ids=[m.natural_id for m in sorted(members, key=lambda x: x.natural_id)],
                severity="warn" if issue != "region_missing" else "block",
                detail={"issue": issue, "count": len(members)},
            )
        )

    store.insert_assignments(conn, result.assignments)
    # 判重阶段发现的冲突（同名弱键、同客户跨区）必须一并入库，
    # 否则报告里的"待办"会少于实际，业务照报告清完还剩一堆
    result.conflicts = list(conflicts) + list(result.conflicts)
    store.insert_conflicts(conn, result.conflicts)

    # ------------------------------------------------------------- 5. 出站
    sink = build_sink(args.sink, cfg.get("crm.api"))
    outbox_records: list[dict] = []
    assignment_by_group = {a.group_id: a for a in result.assignments}

    for group in groups:
        survivor = group.survivor
        members = group.members
        status = assignment_by_group[group.group_id].status
        if status != "assigned":
            continue  # 未定项的组不推 CRM，宁可挂起也不推错数据

        identity = survivor.clean.phone_e164 or survivor.clean.email_norm or survivor.natural_id
        outbox_records.append(
            {
                "idem_key": f"lead:{identity}",
                "entity": "lead",
                "op": "upsert",
                "payload": {
                    "source_row_ids": [m.natural_id for m in members],
                    "company": survivor.clean.company_raw,
                    "contact": survivor.clean.contact_raw,
                    "phone": survivor.clean.phone_e164,
                    "email": survivor.clean.email_norm,
                    "province": survivor.clean.province,
                    "city": survivor.clean.city,
                    "dedupe": {
                        "group_id": group.group_id,
                        "merged_from": len(members) - 1,
                        "rule_ids": group.rule_ids,
                        "rule_version": RULE_VERSION,
                    },
                },
            }
        )
        outbox_records.append(
            {
                "idem_key": f"assignment:{group.group_id}",
                "entity": "assignment",
                "op": "upsert",
                "payload": {
                    "group_id": group.group_id,
                    "region": assignment_by_group[group.group_id].region,
                    "owner": assignment_by_group[group.group_id].owner,
                    "strategy": strategy,
                },
            }
        )

    delivered = sink.deliver(conn, outbox_records)
    conn.commit()

    # ------------------------------------------------------------- 6. 报告
    write_assignment_csv(conn, outdir / "leads_assigned.csv")
    preview_n = dump_payload_preview(conn, outdir / "crm_payload_preview.jsonl")
    report_path = outdir / ("report.md" if args.mode == "demo" else "shadow_report.md")
    write_report(
        report_path,
        conn=conn,
        cfg=cfg,
        args=args,
        raw_count=len(raw_leads),
        groups=groups,
        result=result,
        delivered=delivered,
        review_group_ids=review_group_ids,
        preview_n=preview_n,
    )

    conn.execute(
        "UPDATE run_log SET finished_at = ?, counts_json = ? WHERE run_id = ?",
        (
            store.now_iso(),
            json.dumps(
                {
                    "raw_rows": len(raw_leads),
                    "leads": len(leads),
                    "groups": len(groups),
                    "outbox": len(outbox_records),
                    "conflicts": len(result.conflicts),
                },
                ensure_ascii=False,
            ),
            run_id,
        ),
    )
    conn.commit()

    print(f"[ok] 原始行 {len(raw_leads)} -> 线索 {len(leads)} -> 归并组 {len(groups)}")
    if delivered.target == "dry_run":
        print(
            f"[ok] 出站 dry_run：影子模式，未写入任何记录；"
            f"本次有 {len(outbox_records)} 条本会推送（其中 {delivered.skipped} 条被拦下）"
        )
    else:
        print(f"[ok] 出站 {delivered.target}：新增 {delivered.accepted}，已存在 {delivered.skipped}")
    print(f"[ok] 待办冲突 {len(result.conflicts)} 项")
    print(f"[ok] 报告 {report_path}")
    conn.close()
    return 0


# ------------------------------------------------------------------- 输出物

def write_assignment_csv(conn: sqlite3.Connection, path: Path) -> None:
    rows = conn.execute(
        """
        SELECT a.group_id, a.lead_id, l.phone_e164, l.email_norm, l.company_raw,
               l.province, l.city, l.region AS src_region, a.region, a.owner, a.status,
               a.reason, g.member_count, g.rule_ids, g.survivor_lead_id,
               r.source_file, r.source_row, l.contact_raw
        FROM assignment a
        JOIN lead l   ON l.lead_id = a.lead_id
        JOIN merge_group g ON g.group_id = a.group_id
        JOIN raw_lead r    ON r.raw_id = l.raw_id
        ORDER BY a.region, a.owner, a.group_id
        """
    ).fetchall()

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_EXPORT_FIELDS)
        for row in rows:
            writer.writerow(
                [
                    row["group_id"],
                    row["lead_id"],
                    f'{row["source_file"]}#{row["source_row"]}',
                    row["company_raw"] or "",
                    row["contact_raw"] or "",
                    row["phone_e164"] or "",
                    row["email_norm"] or "",
                    row["province"] or "",
                    row["city"] or "",
                    row["region"] or "",
                    row["owner"] or "",
                    row["status"],
                    row["reason"],
                    row["member_count"],
                    row["rule_ids"] or "",
                    "",
                ]
            )


def _table(rows: list[tuple], headers: list[str]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(out)


def write_report(
    path: Path,
    *,
    conn: sqlite3.Connection,
    cfg: config_mod.Config,
    args: argparse.Namespace,
    raw_count: int,
    groups,
    result,
    delivered,
    review_group_ids: set[str],
    preview_n: int,
) -> None:
    q = lambda sql, *p: conn.execute(sql, p).fetchall()  # noqa: E731

    quality = q("SELECT quality, COUNT(*) c FROM lead GROUP BY quality ORDER BY c DESC")
    status = q(
        "SELECT status, COUNT(*) c FROM assignment GROUP BY status ORDER BY c DESC"
    )
    per_region = q(
        """
        SELECT COALESCE(region,'(未定)') r, owner, COUNT(*) c
        FROM assignment WHERE status='assigned'
        GROUP BY r, owner ORDER BY r, c DESC
        """
    )
    conflict_kinds = q(
        "SELECT kind, severity, COUNT(*) c FROM conflict_queue GROUP BY kind, severity ORDER BY c DESC"
    )
    rule_hits = q(
        """
        SELECT rule_id, action, COUNT(*) c FROM dedupe_decision
        GROUP BY rule_id, action ORDER BY c DESC
        """
    )
    merged = q(
        "SELECT member_count, COUNT(*) c FROM merge_group GROUP BY member_count ORDER BY member_count"
    )
    issues = Counter()
    for row in q("SELECT issues_json FROM lead"):
        for issue in json.loads(row["issues_json"]):
            issues[issue] += 1

    slot_rows = [
        (
            s.key,
            s.value if s.value is not None else "**未定**",
            s.source_label,
            s.owner,
            s.question,
        )
        for s in cfg.slots.values()
    ]

    lines: list[str] = []
    title = "线索去重与分配 —— 运行对账报告" if args.mode == "demo" else "存量数据影子扫描报告"
    lines.append(f"# {title}\n")
    lines.append(
        f"- 运行时间：{store.now_iso()}\n"
        f"- 模式：`{args.mode}`　出站通道：`{delivered.target}`\n"
        f"- 规则版本：`{RULE_VERSION}`\n"
        f"- 输入文件：{len(args.input)} 个，原始行 {raw_count} 条\n"
        f"- 数据库：`{args.db}`\n"
    )

    lines.append("## 1. 一句话结论\n")
    assigned = sum(r["c"] for r in status if r["status"] == "assigned")
    pending = sum(r["c"] for r in status if r["status"] != "assigned")
    outbox_clause = (
        "影子模式未产生任何出站报文。"
        if delivered.target == "dry_run"
        else f"出站报文 {delivered.accepted} 条已写入本地 outbox，等 CRM 开通后回放。"
    )
    lines.append(
        f"本次 {raw_count} 条原始行归并为 **{len(groups)}** 条线索，"
        f"其中 **{assigned}** 条已按地域落到大区与销售，"
        f"**{pending}** 条因未拍板口径挂起，**{len(result.conflicts)}** 项待人工处理。"
        f"{outbox_clause}\n"
    )
    if args.mode == "shadow":
        lines.append(
            "> 影子模式：**未对存量数据做任何写操作**，仅产出画像，供是否清洗的决策使用。\n"
        )

    lines.append("## 2. 未决插槽台账（本次运行实际采用的口径）\n")
    lines.append(_table(slot_rows, ["插槽", "本次取值", "来源", "决策人", "待定问题"]))
    lines.append("")

    lines.append("## 3. 本次结果依赖的草稿值\n")
    lines.append("\n".join(f"- {f}" for f in cfg.region_draft_flags()))
    lines.append("\n> 以上为草稿，业务确认后需重跑；重跑是确定性的，不需要人工比对。\n")

    lines.append("## 4. 采集与清洗\n")
    lines.append(_table([(r["quality"], r["c"]) for r in quality], ["质量分级", "条数"]))
    lines.append("")
    if issues:
        lines.append(
            _table(
                [(k, v) for k, v in issues.most_common()],
                ["清洗问题", "条数"],
            )
        )
        lines.append("")

    lines.append("## 5. 判重\n")
    lines.append(
        _table([(r["member_count"], r["c"]) for r in merged], ["组内原始行数", "组数"])
    )
    lines.append("")
    lines.append(_table([(r["rule_id"], r["action"], r["c"]) for r in rule_hits],
                        ["规则", "动作", "命中次数"]))
    lines.append("")
    lines.append("### 部分决策留痕（为什么合并 / 为什么没合并）\n")
    sample = q(
        """
        SELECT rule_id, action, confidence, key_value, lead_ids, reason
        FROM dedupe_decision ORDER BY decision_id LIMIT 12
        """
    )
    lines.append(
        _table(
            [
                (
                    r["rule_id"],
                    r["action"],
                    f'{r["confidence"]:.2f}',
                    r["key_value"],
                    ", ".join(json.loads(r["lead_ids"])),
                    r["reason"],
                )
                for r in sample
            ],
            ["规则", "动作", "置信度", "命中键值", "涉及原始行", "理由"],
        )
    )
    lines.append("")

    lines.append("## 6. 分配\n")
    lines.append(_table([(r["status"], r["c"]) for r in status], ["状态", "条数"]))
    lines.append("")
    lines.append(_table(per_region, ["大区", "归属销售", "已分配条数"]))
    lines.append("")
    if result.load_snapshot:
        lines.append("负载快照（load_balanced 策略下用于挑最少者）：\n")
        lines.append(_table(sorted(result.load_snapshot.items()), ["大区/销售", "在手条数"]))
        lines.append("")

    lines.append("## 7. 待人工处理\n")
    if conflict_kinds:
        lines.append(
            _table([(r["kind"], r["severity"], r["c"]) for r in conflict_kinds],
                   ["类型", "级别", "条数"])
        )
    else:
        lines.append("无。")
    lines.append("")

    lines.append("## 8. 出站报文\n")
    if delivered.target == "dry_run":
        lines.append(
            f"影子模式：出站通道降级为 `dry_run`，**未写入任何报文**。"
            f"本次有 {delivered.skipped} 条本会推送（每条线索 1 条 lead + 1 条 assignment）。\n"
        )
    else:
        lines.append(
            f"共 {delivered.accepted} 条写入 `crm_outbox`（target=`{delivered.target}`），"
            f"状态均为 `pending`；已导出前 {preview_n} 条到 `crm_payload_preview.jsonl`。\n"
        )
    lines.append(
        "> 未定项的线索**不会**进入出站队列。宁可挂起也不推不确定性到 CRM，"
        "因为 CRM 侧的写入会触发销售跟进动作，回退成本远高于重跑。\n"
    )

    path.write_text("\n".join(lines), encoding="utf-8")


# ------------------------------------------------------------------- 命令行

def parse_sets(pairs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in pairs:
        key, sep, value = item.partition("=")
        if not sep:
            raise SystemExit(f"--set 需要 key=value 形式，收到：{item}")
        out[key.strip()] = value.strip()
    return out


def cmd_slots(args: argparse.Namespace) -> int:
    cfg = config_mod.load(args.config)
    rows = [
        (
            s.key,
            s.value if s.value is not None else "未定",
            "必填" if s.required_for_run else "非必填",
            ", ".join(s.options),
            s.owner,
            s.question,
        )
        for s in cfg.slots.values()
    ]
    print(_table(rows, ["插槽", "当前值", "是否阻塞运行", "可选值", "决策人", "待定问题"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lead_dedup_demo", description="线索去重与分配 Demo")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default="lead_dedup_demo/config/pipeline.json")

    run_p = sub.add_parser("run", parents=[common], help="跑一次完整流程")
    run_p.add_argument("--input", action="append", required=True, help="<csv路径>:<来源>，可多次")
    run_p.add_argument("--db", default="out/demo.sqlite")
    run_p.add_argument("--outdir", default="out")
    run_p.add_argument("--mode", choices=["demo", "shadow"], default="demo")
    run_p.add_argument("--sink", choices=["local_outbox", "dry_run", "crm_api"], default=None)
    run_p.add_argument("--set", action="append", help="显式覆盖未决插槽：key=value，可多次")
    run_p.set_defaults(func=run)

    slots_p = sub.add_parser("slots", parents=[common], help="只看未决插槽台账")
    slots_p.set_defaults(func=cmd_slots)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "sink", None) is None:
        # 默认跟随配置里的写入通道（当前是 local_outbox，因为 CRM API 未开）
        args.sink = config_mod.load(args.config).get("crm.write_mode", "local_outbox")
    if getattr(args, "mode", "demo") == "shadow" and args.sink == "local_outbox":
        args.sink = "dry_run"  # 影子模式不应产生任何出站记录
    try:
        return args.func(args)
    except config_mod.MissingSlot as exc:
        print(f"[阻塞] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
