"""采集：CSV → RawRow。

只做三件事：读字节（记 sha256 供对账）、解编码、按列映射取字段。
不做任何清洗，脏数据原样进入下一层，保证"丢没丢、丢在哪一步"可追溯。
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path

from .config import SourceConfig
from .models import RawRow, SourceKind


@dataclass
class SourceStats:
    kind: str
    path: str
    encoding: str
    sha256: str
    total_rows: int = 0
    kept_rows: int = 0
    skipped_blank: int = 0
    skipped_repeated_header: int = 0
    missing_columns: list[str] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "path": self.path,
            "encoding": self.encoding,
            "sha256": self.sha256,
            "total_rows": self.total_rows,
            "kept_rows": self.kept_rows,
            "skipped_blank": self.skipped_blank,
            "skipped_repeated_header": self.skipped_repeated_header,
            "missing_columns": self.missing_columns,
            "extra_columns": self.extra_columns,
        }


def read_source(cfg: SourceConfig, workspace: Path) -> tuple[list[RawRow], SourceStats]:
    full_path = (workspace / cfg.path) if not Path(cfg.path).is_absolute() else Path(cfg.path)
    if not full_path.exists():
        raise FileNotFoundError(f"数据源文件不存在: {full_path}")
    data = full_path.read_bytes()
    stats = SourceStats(
        kind=cfg.kind,
        path=str(full_path),
        encoding=cfg.encoding,
        sha256=hashlib.sha256(data).hexdigest(),
    )

    text = data.decode(cfg.encoding, errors="replace")
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header is None:
        raise ValueError(f"数据源为空文件（没有表头）: {full_path}")
    header = [cell.strip() for cell in header]
    index = {name: i for i, name in enumerate(header)}

    expected = {col for col in cfg.columns.values() if col}
    stats.missing_columns = sorted(expected - set(header))
    stats.extra_columns = sorted(set(header) - expected)

    source = SourceKind(cfg.kind)
    rows: list[RawRow] = []
    for line_no, values in enumerate(reader, start=2):
        stats.total_rows += 1
        if not any(cell.strip() for cell in values):
            stats.skipped_blank += 1
            continue
        if [cell.strip() for cell in values] == header:      # 文件中间又被贴了一次表头
            stats.skipped_repeated_header += 1
            continue
        payload = {
            name: (values[i].strip() if i < len(values) else "")
            for name, i in index.items()
        }
        rows.append(RawRow(source=source, line_no=line_no, payload=payload))
        stats.kept_rows += 1
    return rows, stats
