"""CRM 写入适配层。

正式写入 API 下周三才有权限，所以这里把"接口形状"先定下来，
Demo 走 DryRunWriter：只产出"将要写入"的 payload（NDJSON），
权限一到，换成 HttpCrmWriter 即可，上游一行不用改。

幂等键：external_id = cluster_id。
    同一条线索重跑只会 upsert 同一条记录，不会重复建单。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .models import Assignment, MasterLead


def build_payload(master: MasterLead, assignment: Optional[Assignment]) -> dict[str, Any]:
    return {
        "external_id": master.cluster_id,
        "region": str(master.region),
        "owner": assignment.rep if assignment else None,
        "fields": master.fields,
        "dedup": {
            "decision": str(master.decision),
            "rule": str(master.rule),
            "confidence": str(master.confidence),
            "member_row_ids": master.member_ids,
            "source_files": master.source_files,
        },
        "flags": master.flags,
    }


class DryRunWriter:
    """只落盘、不调用任何外部接口。"""

    mode = "dry_run"

    def __init__(self, out_path: Path) -> None:
        self.out_path = out_path
        self.count = 0
        self._fh = None

    def __enter__(self) -> "DryRunWriter":
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.out_path.open("w", encoding="utf-8")
        return self

    def __exit__(self, *exc: object) -> None:
        if self._fh:
            self._fh.close()

    def write(self, master: MasterLead, assignment: Optional[Assignment]) -> None:
        assert self._fh is not None
        self._fh.write(json.dumps(build_payload(master, assignment), ensure_ascii=False) + "\n")
        self.count += 1


class HttpCrmWriter:
    """占位：等正式 CRM 的写入 API 权限（预计下周三）。"""

    mode = "http"

    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url
        self.token = token

    def write(self, master: MasterLead, assignment: Optional[Assignment]) -> None:
        raise NotImplementedError(
            "CRM 写入 API 权限未开通，禁止提前接真接口。"
            "请先用 dry_run 跑通，权限开通后在此实现。"
            "待补槽位：接口地址、鉴权方式、字段映射、幂等键约定、限流与重试策略。"
        )


def make_writer(mode: str, out_path: Path, **kwargs: Any):
    if mode == "dry_run":
        return DryRunWriter(out_path)
    if mode == "http":
        return HttpCrmWriter(kwargs.get("base_url", ""), kwargs.get("token", ""))
    raise ValueError(f"未知的 CRM 写入模式：{mode}")
