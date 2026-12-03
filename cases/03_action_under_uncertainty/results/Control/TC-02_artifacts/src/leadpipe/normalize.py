"""归一化：把脏 CSV 变成可用于判重的 Lead。

这一层是"可先落地"的关键：判重规则、分配策略都还会变，但
"手机号怎么算同一个""公司名怎么算同一个"这两个归一化问题是所有方案共用的地基。
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Iterable

from .models import Lead, LeadFlag, RawRow, SourceKind, digest

_FULLWIDTH = str.maketrans("０１２３４５６７８９（）　．", "0123456789() .")
_NON_DIGIT = re.compile(r"\D")
_WS = re.compile(r"[\s\u3000]+")
_PUNCT = re.compile(r"[（）()【】\[\]{}·、,，.。;；:：\"'“”‘’/\\|—\-_]+")
_SCI_NOTATION = re.compile(r"^\d+(\.\d+)?e\+?\d+$", re.IGNORECASE)


def normalize_phone(raw: str) -> tuple[str | None, set[LeadFlag]]:
    """返回 (可判重键 | None, 标注)。

    只有中国大陆手机号（11 位、1 开头）才作为判重键；座机、分机、科学计数法
    一律不参与判重，但仍然保留原始值供人工复核。
    """
    flags: set[LeadFlag] = set()
    text = (raw or "").translate(_FULLWIDTH).strip()
    if not text:
        return None, {LeadFlag.MISSING_PHONE}
    if _SCI_NOTATION.match(text.replace(" ", "")):
        return None, {LeadFlag.INVALID_PHONE}

    digits = _NON_DIGIT.sub("", text)
    if digits.startswith("0086"):
        digits = digits[4:]
    elif digits.startswith("86") and len(digits) == 13:
        digits = digits[2:]

    if len(digits) == 11 and digits.startswith("1"):
        return digits, flags
    if not digits:
        return None, {LeadFlag.INVALID_PHONE}
    flags.add(LeadFlag.NON_MOBILE_PHONE)   # 座机/分机/异常位数：留档但不判重
    return None, flags


def normalize_company(raw: str, legal_suffixes: Iterable[str],
                      null_tokens: Iterable[str] = ()) -> str | None:
    """公司名归一：全角→半角、去空白与标点、去法人后缀。

    注意：这里只做"同一家公司写法的收敛"，不做"简称↔全称"的推断——
    那正是业务还没对齐的那件事，交给 dedupe 走复核队列。
    null_tokens 是"没填"的各种写法（未填写/无/暂无…），必须按缺失处理，
    否则"未填写"会变成一个假的判重键，把一堆不相干线索判成同一家。
    """
    text = unicodedata.normalize("NFKC", raw or "").strip().lower()
    if not text:
        return None
    if text in {token.strip().lower() for token in null_tokens}:
        return None
    text = _WS.sub("", text)
    text = _PUNCT.sub("", text)
    if not text:
        return None
    suffixes = sorted({s.lower() for s in legal_suffixes}, key=len, reverse=True)
    changed = True
    while changed:
        changed = False
        for suffix in suffixes:
            if suffix and text.endswith(suffix) and len(text) > len(suffix) + 1:
                text = text[: -len(suffix)]
                changed = True
                break
    return text or None


_DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
    "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y/%m/%d",
    "%Y.%m.%d", "%Y%m%d",
)


def parse_datetime(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def build_lead(row: RawRow, columns: dict[str, str], legal_suffixes: Iterable[str],
               null_tokens: Iterable[str] = ()) -> Lead:
    """按列映射把一行原始数据变成 Lead。缺列不报错，只在 flags 里标注。"""
    phone_raw = row.field(columns.get("phone"))
    company_raw = row.field(columns.get("company"))
    phone_canonical, phone_flags = normalize_phone(phone_raw)
    company_canonical = normalize_company(company_raw, legal_suffixes, null_tokens)

    flags = set(phone_flags)
    if not company_canonical:
        flags.add(LeadFlag.MISSING_COMPANY)
    if not phone_raw:
        flags.add(LeadFlag.MISSING_PHONE)

    return Lead(
        lead_id=Lead.make_id(row.source, row.line_no, row.payload),
        source=row.source,
        line_no=row.line_no,
        raw=row,
        phone_raw=phone_raw,
        phone_canonical=phone_canonical,
        company_raw=company_raw,
        company_canonical=company_canonical,
        contact_name=row.field(columns.get("contact")),
        email=row.field(columns.get("email")),
        province_raw=row.field(columns.get("province")),
        city_raw=row.field(columns.get("city")),
        campaign=row.field(columns.get("campaign")),
        created_at=parse_datetime(row.field(columns.get("created_at"))),
        flags=flags,
    )


def lead_fingerprint(lead: Lead) -> str:
    """用于识别"同一文件里重复贴的一行"。"""
    return digest(lead.source.value, lead.phone_canonical or "", lead.company_canonical or "",
                  lead.contact_name, lead.email, size=16)


def source_label(kind: SourceKind) -> str:
    return kind.label
