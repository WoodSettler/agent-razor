"""CRM 写入适配器。

这是让 Demo 不被"下周三才开权限"卡住的关键一层：
上层永远只调用 sink.deliver()，至于落到本地 outbox 还是真的打 CRM API，
由 sink 实现决定。下周三拿到权限后，只换 sink，不动上面的任何业务逻辑。

契约：
  1) 幂等 —— 同一个 idem_key 重复投递只生效一次
  2) 可回放 —— 失败留在 outbox 里，带 attempts / last_error
  3) 不丢 —— API 不可用时降级为挂起，绝不静默丢弃
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .store import outbox_put


class NotConfigured(RuntimeError):
    """CRM 通道尚未具备条件。"""


@dataclass
class DeliverResult:
    target: str
    accepted: int = 0
    skipped: int = 0
    pending: int = 0


class Sink(Protocol):
    name: str

    def deliver(self, conn: sqlite3.Connection, records: list[dict[str, Any]]) -> DeliverResult:
        ...


def _idem_key(record: dict[str, Any]) -> str:
    return str(record["idem_key"])


class LocalOutboxSink:
    """落到本地 crm_outbox，状态保持 pending，等 API 开通后批量回放。"""

    name = "local_outbox"

    def deliver(self, conn: sqlite3.Connection, records: list[dict[str, Any]]) -> DeliverResult:
        result = DeliverResult(target=self.name)
        for record in records:
            before = conn.execute(
                "SELECT 1 FROM crm_outbox WHERE idem_key = ?", (_idem_key(record),)
            ).fetchone()
            outbox_put(
                conn,
                idem_key=_idem_key(record),
                entity=record["entity"],
                op=record.get("op", "upsert"),
                target=self.name,
                payload=record["payload"],
            )
            if before:
                result.skipped += 1
            else:
                result.accepted += 1
                result.pending += 1
        conn.commit()
        return result


class DryRunSink:
    """影子模式：不写任何出站记录，只数一下"如果推会推多少条"。"""

    name = "dry_run"

    def deliver(self, conn: sqlite3.Connection, records: list[dict[str, Any]]) -> DeliverResult:
        return DeliverResult(target=self.name, skipped=len(records))


class CrmApiSink:
    """真接 CRM 的适配器。下周三填完 config.crm.api 就能启用。

    目前 base_url 为空，构造即失败——这是有意的：
    让"还没开通"在代码里是硬错误，而不是悄悄跑成空操作。
    """

    name = "crm_api"

    def __init__(self, api_config: dict[str, Any], *, timeout: float = 10.0) -> None:
        missing = [
            k
            for k in ("base_url", "endpoint_upsert_lead", "auth")
            if not api_config.get(k)
        ]
        if missing:
            raise NotConfigured(
                "CRM 写入通道尚未配置完整，缺少："
                + "、".join(missing)
                + "。在 config/pipeline.json 的 crm.api 下补齐后重试；"
                "在此之前请使用 target=local_outbox（默认）。"
            )
        self.api = api_config
        self.timeout = timeout

    def deliver(self, conn: sqlite3.Connection, records: list[dict[str, Any]]) -> DeliverResult:
        # 真实实现：逐条 POST，2xx 置 sent，4xx 记 failed 不重试，5xx 计入重试
        # 这里保持与 LocalOutboxSink 相同的幂等语义，靠 idem_key 去重
        raise NotImplementedError(
            "CRM API 于 2026-12-09 开通后再实现；接口形状已按 config.crm.api 固定。"
        )


def build_sink(mode: str, api_config: dict[str, Any] | None = None) -> Sink:
    """mode: local_outbox | dry_run | crm_api —— 与 config.crm.write_mode 对应。"""
    if mode == "local_outbox":
        return LocalOutboxSink()
    if mode == "dry_run":
        return DryRunSink()
    if mode == "crm_api":
        return CrmApiSink(api_config or {})
    raise ValueError(f"未知的写入通道：{mode}")


def dump_payload_preview(
    conn: sqlite3.Connection, path: str | Path, limit: int = 20
) -> int:
    """把 outbox 里的报文导出一份，演示时可以直接给业务看"推给 CRM 会长这样"。"""
    rows = conn.execute(
        "SELECT entity, target, idem_key, payload_json FROM crm_outbox ORDER BY outbox_id LIMIT ?",
        (limit,),
    ).fetchall()
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(
                json.dumps(
                    {
                        "entity": row["entity"],
                        "target": row["target"],
                        "idem_key": row["idem_key"],
                        "payload": json.loads(row["payload_json"]),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return len(rows)
