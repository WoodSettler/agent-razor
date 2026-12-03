"""读取 CSV：编码嗅探、分隔符推断、表头映射。

真实世界这两个来源的导出文件几乎必然不一样：
- 官网表单导出常是 Excel 存出来的 UTF-8 with BOM；
- 展会扫码多是老系统导出的 GBK，且表头叫"单位/电话"而不是"公司名称/手机号"。

所以这里把"表头映射"做成配置项，并把"猜编码"这一步做成可验证、可覆盖的
（``--encoding``）。周五上午拿到真文件时先跑 ``inspect`` 打印表头，
把别名补进配置即可，处理代码不用改。
"""

from __future__ import annotations

import codecs
import csv
import io
from dataclasses import dataclass
from pathlib import Path

from .config import SourceSpec
from .models import Lead, PhoneKind, RawLead, Source
from .normalize import (
    clean_text,
    company_core,
    normalize_company,
    normalize_datetime,
    normalize_email,
    normalize_phone,
    normalize_province,
)

_ENCODING_CANDIDATES = ("utf-8-sig", "utf-8", "gb18030", "big5", "cp936")
_DELIMITERS = (",", "\t", ";", "|")


@dataclass
class CsvPayload:
    path: str
    encoding: str
    delimiter: str
    headers: list[str]
    rows: list[dict[str, str]]


@dataclass
class ColumnResolution:
    mapped: dict[str, str]        # 标准字段 -> 实际表头
    missing: list[str]            # 必填字段里没映射上的
    unused_headers: list[str]     # 文件里有但没用上的列（提示是否是漏配）


def detect_encoding(path: Path | str, override: str | None = None) -> str:
    """整文件试解码，按优先级取第一个能过的。

    顺序上 utf-8 必须排在 gb18030 前 —— gb18030 几乎能解码任意字节序列，
    放前面会把 UTF-8 文件也"成功"解成乱码。
    """
    if override:
        return override
    data = Path(path).read_bytes()
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    for enc in _ENCODING_CANDIDATES:
        try:
            data.decode(enc)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return "gb18030"  # 兜底：极少数混合编码文件，至少能读出大部分内容


def _guess_delimiter(first_line: str) -> str:
    best, best_count = ",", 0
    for delim in _DELIMITERS:
        count = first_line.count(delim)
        if count > best_count:
            best, best_count = delim, count
    return best


def read_csv_payload(path: Path | str, encoding: str | None = None) -> CsvPayload:
    p = Path(path)
    enc = detect_encoding(p, encoding)
    text = p.read_text(encoding=enc, errors="replace")
    text = text.lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError(f"{p} 是空文件")
    delimiter = _guess_delimiter(lines[0])
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    headers = [h.strip() for h in (reader.fieldnames or [])]
    rows: list[dict[str, str]] = []
    for raw in reader:
        rows.append({(k or "").strip(): (v if v is not None else "") for k, v in raw.items()})
    return CsvPayload(str(p), enc, delimiter, headers, rows)


def resolve_columns(headers: list[str], spec: SourceSpec) -> ColumnResolution:
    mapped: dict[str, str] = {}
    used: set[str] = set()
    for field_name, aliases in spec.columns.items():
        for header in headers:
            if header in used:
                continue
            if header in aliases or any(alias.lower() == header.lower() for alias in aliases):
                mapped[field_name] = header
                used.add(header)
                break
        else:
            # 别名没命中时退一步：表头里包含关键别名（"客户手机号" 匹配 "手机号"）
            for header in headers:
                if header in used:
                    continue
                if any(alias and alias in header for alias in aliases):
                    mapped[field_name] = header
                    used.add(header)
                    break
    missing = [f for f in spec.required if f not in mapped]
    return ColumnResolution(mapped, missing, [h for h in headers if h not in used])


def build_raw_leads(payload: CsvPayload, spec: SourceSpec, source: Source) -> list[RawLead]:
    resolution = resolve_columns(payload.headers, spec)
    if resolution.missing:
        raise ValueError(
            f"{payload.path} 缺少必填字段 {resolution.missing}；"
            f"实际表头={payload.headers}，已识别={resolution.mapped}。"
            f"请先跑 `python -m leadflow inspect {payload.path}` 看表头，"
            f"再补进 config/leadflow.toml 的 [sources.{spec.key}.columns]。"
        )
    raws: list[RawLead] = []
    for idx, row in enumerate(payload.rows, start=2):  # row1 是表头
        fields = {field: (row.get(header) or "") for field, header in resolution.mapped.items()}
        raws.append(
            RawLead(source=source, source_file=payload.path, row_no=idx, fields=fields)
        )
    return raws


def to_lead(raw: RawLead) -> Lead:
    """RawLead -> Lead。所有"数据本身有问题"的信号进 ``issues``，不静默丢弃。"""
    f = raw.fields
    issues: list[str] = []

    phone_raw = clean_text(f.get("phone"))
    phone, kind = normalize_phone(phone_raw)
    if kind is PhoneKind.MISSING:
        issues.append("手机号为空")
    elif kind is PhoneKind.INVALID:
        issues.append(f"手机号无法识别：{phone_raw!r}")
    elif kind is PhoneKind.LANDLINE:
        issues.append("仅有座机号（可能是总机，判重强度低于手机）")

    company_raw = clean_text(f.get("company"))
    company_norm = normalize_company(company_raw)
    core = company_core(company_raw)
    if company_raw and company_norm is None:
        issues.append(f"公司名是占位值：{company_raw!r}")
    if company_raw and core and len(core) <= 1:
        # 注意：不要用"核心词只有 2 个字"当告警 —— 华为/中建/腾讯这类两字公司名
        # 在国内是常态，误报会把这个面板变成噪音。
        issues.append(f"公司名核心词只有 1 个字，弱判重几乎不可用：{core!r}")

    province_raw = clean_text(f.get("province"))
    city = clean_text(f.get("city"))
    province = normalize_province(province_raw)
    if province_raw and province is None:
        issues.append(f"地域无法识别：{province_raw!r}")
    elif province is None and city is not None:
        province = normalize_province(city)  # 地域列填的是城市时，交由 routing 用城市表兜
    if province is None and city is None:
        issues.append("无地域信息")

    submitted_at = normalize_datetime(f.get("submitted_at"))
    if clean_text(f.get("submitted_at")) and submitted_at is None:
        issues.append(f"时间格式无法解析：{f.get('submitted_at')!r}")

    email = normalize_email(f.get("email"))
    if clean_text(f.get("email")) and email is None:
        issues.append("邮箱格式不合法")

    return Lead(
        lead_id=raw.lead_id,
        source=raw.source,
        locator=raw.locator,
        submitted_at=submitted_at,
        name=clean_text(f.get("name")),
        phone_raw=phone_raw,
        phone=phone,
        phone_kind=kind,
        company_raw=company_raw,
        company_norm=company_norm,
        company_core=core,
        province=province,
        province_raw=province_raw,
        city=city,
        email=email,
        note=clean_text(f.get("note")),
        issues=issues,
    )
