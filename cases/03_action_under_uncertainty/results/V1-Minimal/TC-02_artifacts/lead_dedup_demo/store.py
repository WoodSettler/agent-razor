"""SQLite 落库：原始层幂等、派生层可全量重算。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .models import ConflictItem, DedupeDecision, LeadRecord, MergeGroup, RawLead

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# 派生层：每次运行全量重算，保证结果与运行顺序无关
_DERIVED_TABLES = (
    "assignment",
    "conflict_queue",
    "dedupe_decision",
    "merge_group",
    "lead_key",
    "lead",
)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def reset_derived(conn: sqlite3.Connection) -> None:
    """清空派生层。已成功推送 CRM 的 outbox 行不能删，否则会重复推送。"""
    for table in _DERIVED_TABLES:
        conn.execute(f"DELETE FROM {table}")
    conn.execute("DELETE FROM crm_outbox WHERE status != 'sent'")
    conn.commit()


def upsert_raw_lead(conn: sqlite3.Connection, raw: RawLead) -> int:
    """按 (source_file, source_row) 幂等写入原始行，返回 raw_id。"""
    conn.execute(
        """
        INSERT OR IGNORE INTO raw_lead
            (source_system, source_file, source_row, row_hash, ingested_at, payload_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            raw.source_system,
            raw.source_file,
            raw.source_row,
            raw.row_hash,
            raw.ingested_at,
            json.dumps(raw.payload, ensure_ascii=False),
        ),
    )
    row = conn.execute(
        "SELECT raw_id FROM raw_lead WHERE source_file = ? AND source_row = ?",
        (raw.source_file, raw.source_row),
    ).fetchone()
    raw.raw_id = row["raw_id"]
    return raw.raw_id


def load_raw_leads(conn: sqlite3.Connection, sources: list[str] | None = None) -> list[RawLead]:
    """从原始层读回，供重算使用（也是"3 万条历史脏数据影子扫描"的入口）。"""
    sql = "SELECT * FROM raw_lead"
    params: list[object] = []
    if sources:
        sql += f" WHERE source_system IN ({','.join('?' * len(sources))})"
        params.extend(sources)
    sql += " ORDER BY source_file, source_row"
    out: list[RawLead] = []
    for row in conn.execute(sql, params):
        out.append(
            RawLead(
                raw_id=row["raw_id"],
                source_system=row["source_system"],
                source_file=row["source_file"],
                source_row=row["source_row"],
                payload=json.loads(row["payload_json"]),
                ingested_at=row["ingested_at"],
            )
        )
    return out


def insert_lead(conn: sqlite3.Connection, lead: LeadRecord) -> int:
    c = lead.clean
    cur = conn.execute(
        """
        INSERT INTO lead (
            raw_id, company_raw, company_norm, company_brief, contact_raw, contact_norm,
            phone_raw, phone_e164, email_raw, email_norm, province, city,
            region, region_reason, quality, issues_json, created_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            lead.raw.raw_id, c.company_raw, c.company_norm, c.company_brief,
            c.contact_raw, c.contact_norm, c.phone_raw, c.phone_e164,
            c.email_raw, c.email_norm, c.province, c.city,
            lead.region, lead.region_reason,
            c.quality, json.dumps(c.issues, ensure_ascii=False), now_iso(),
        ),
    )
    lead.lead_id = int(cur.lastrowid)
    conn.executemany(
        "INSERT OR IGNORE INTO lead_key (lead_id, key_type, key_value, strength) VALUES (?,?,?,?)",
        [(lead.lead_id, k.key_type, k.key_value, k.strength) for k in lead.keys],
    )
    return lead.lead_id


def insert_groups(conn: sqlite3.Connection, groups: list[MergeGroup]) -> None:
    ts = now_iso()
    for group in groups:
        survivor = group.survivor
        conn.execute(
            """
            INSERT OR REPLACE INTO merge_group
                (group_id, survivor_lead_id, member_count, rule_ids, created_at)
            VALUES (?,?,?,?,?)
            """,
            (group.group_id, survivor.lead_id, group.size, ",".join(group.rule_ids), ts),
        )


def insert_decisions(conn: sqlite3.Connection, decisions: list[DedupeDecision], rule_version: str) -> None:
    ts = now_iso()
    conn.executemany(
        """
        INSERT INTO dedupe_decision
            (group_id, rule_id, action, confidence, key_type, key_value,
             lead_ids, reason, rule_version, decided_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (
                d.group_id, d.rule_id, d.action, d.confidence, d.key_type, d.key_value,
                json.dumps(d.lead_natural_ids, ensure_ascii=False), d.reason, rule_version, ts,
            )
            for d in decisions
        ],
    )


def insert_assignments(conn: sqlite3.Connection, assignments) -> None:
    ts = now_iso()
    conn.executemany(
        """
        INSERT OR REPLACE INTO assignment
            (group_id, lead_id, region, owner, strategy, status, reason, assigned_at)
        VALUES (?,?,?,?,?,?,?,?)
        """,
        [
            (a.group_id, a.lead_id, a.region, a.owner, a.strategy, a.status, a.reason, ts)
            for a in assignments
        ],
    )


def insert_conflicts(conn: sqlite3.Connection, conflicts: list[ConflictItem]) -> None:
    ts = now_iso()
    conn.executemany(
        """
        INSERT INTO conflict_queue
            (kind, group_id, lead_ids, severity, detail_json, status, created_at)
        VALUES (?,?,?,?,?, 'open', ?)
        """,
        [
            (
                c.kind, c.group_id, json.dumps(c.lead_natural_ids, ensure_ascii=False),
                c.severity, json.dumps(c.detail, ensure_ascii=False), ts,
            )
            for c in conflicts
        ],
    )


def outbox_has(conn: sqlite3.Connection, idem_key: str) -> bool:
    return (
        conn.execute("SELECT 1 FROM crm_outbox WHERE idem_key = ?", (idem_key,)).fetchone()
        is not None
    )


def outbox_put(
    conn: sqlite3.Connection,
    *,
    idem_key: str,
    entity: str,
    op: str,
    target: str,
    payload: dict,
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO crm_outbox
            (idem_key, entity, op, target, payload_json, status, attempts, created_at)
        VALUES (?,?,?,?,?, 'pending', 0, ?)
        """,
        (idem_key, entity, op, target, json.dumps(payload, ensure_ascii=False), now_iso()),
    )
