"""存量脏数据体检（只读）。

存在的意义：把"要不要顺手清洗 3 万条历史数据"这个未决问题，
先降级成一个可逆、可量化的动作 —— 先看清有什么，再决定动不动。
本模块只读取、只统计，不写回、不修改任何一行原始数据。
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .models import Region
from .normalize import clean_text, company_keys, normalize_phone
from .routing import RegionRouter


@dataclass
class LegacyProfile:
    path: str
    total_rows: int = 0
    empty_phone: int = 0
    invalid_phone: int = 0
    valid_phone: int = 0
    empty_company: int = 0
    shortname_only_no_phone: int = 0
    branch_rows: int = 0
    both_keys_missing: int = 0
    phone_duplicate_rows: int = 0
    company_duplicate_rows: int = 0
    region_unknown: int = 0
    region_out_of_scope: int = 0
    samples: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "total_rows": self.total_rows,
            "empty_phone": self.empty_phone,
            "invalid_phone": self.invalid_phone,
            "valid_phone": self.valid_phone,
            "empty_company": self.empty_company,
            "shortname_only_no_phone": self.shortname_only_no_phone,
            "branch_rows": self.branch_rows,
            "both_keys_missing": self.both_keys_missing,
            "phone_duplicate_rows": self.phone_duplicate_rows,
            "company_duplicate_rows": self.company_duplicate_rows,
            "region_unknown": self.region_unknown,
            "region_out_of_scope": self.region_out_of_scope,
        }


def profile_legacy(
    path: Path,
    *,
    encoding: str = "utf-8-sig",
    phone_col: str = "",
    company_col: str = "",
    province_col: str = "",
    city_col: str = "",
    router: Optional[RegionRouter] = None,
    sample_limit: int = 5,
) -> LegacyProfile:
    """只读体检。列名留空时按表头自动猜测。"""
    result = LegacyProfile(path=str(path))
    if not path.exists():
        raise FileNotFoundError(f"存量文件不存在：{path}")

    phones: dict[str, int] = {}
    companies: dict[str, int] = {}

    with path.open("r", encoding=encoding, newline="") as fh:
        reader = csv.DictReader(fh)
        header = [clean_text(h) for h in (reader.fieldnames or [])]

        def guess(aliases: tuple[str, ...], given: str) -> str:
            if given and given in header:
                return given
            for alias in aliases:
                if alias in header:
                    return alias
            return ""

        pcol = guess(("手机号", "手机", "联系电话", "电话"), phone_col)
        ccol = guess(("公司名称", "公司", "企业名称", "单位名称"), company_col)
        provcol = guess(("省份", "省", "所在省份"), province_col)
        citycol = guess(("城市", "所在城市", "市"), city_col)

        for row in reader:
            result.total_rows += 1
            phone_raw = clean_text(row.get(pcol, "")) if pcol else ""
            company_raw = clean_text(row.get(ccol, "")) if ccol else ""
            phone, ok = normalize_phone(phone_raw)
            keys = company_keys(company_raw)

            if not phone_raw:
                result.empty_phone += 1
            elif ok and phone:
                result.valid_phone += 1
                phones[phone] = phones.get(phone, 0) + 1
            else:
                result.invalid_phone += 1

            if not keys.norm:
                result.empty_company += 1
            else:
                companies[keys.norm] = companies.get(keys.norm, 0) + 1
                if keys.is_branch:
                    result.branch_rows += 1
                if keys.is_shortname and not ok:
                    result.shortname_only_no_phone += 1
                    if len(result.samples) < sample_limit:
                        result.samples.append(
                            {"company": company_raw, "phone": phone_raw, "type": "简称且无手机号"}
                        )

            if not ok and not keys.norm:
                result.both_keys_missing += 1

            if router is not None:
                province = clean_text(row.get(provcol, "")) if provcol else ""
                city = clean_text(row.get(citycol, "")) if citycol else ""
                region, _basis, _ok = router.resolve(province, city)
                if region is Region.UNKNOWN:
                    result.region_unknown += 1
                elif region is Region.OUT_OF_SCOPE:
                    result.region_out_of_scope += 1

    result.phone_duplicate_rows = sum(n - 1 for n in phones.values() if n > 1)
    result.company_duplicate_rows = sum(n - 1 for n in companies.values() if n > 1)
    return result


def render_profile(p: LegacyProfile) -> str:
    d = p.as_dict()
    lines = [
        "=" * 68,
        "存量线索数据体检（只读，未修改任何一行）",
        "=" * 68,
        f"文件                  : {d['path']}",
        f"总行数                : {d['total_rows']}",
        "",
        f"手机号为空            : {d['empty_phone']}",
        f"手机号填了但不可用    : {d['invalid_phone']}",
        f"手机号有效            : {d['valid_phone']}",
        f"公司名为空            : {d['empty_company']}",
        f"仅公司简称且无手机号  : {d['shortname_only_no_phone']}   <- 判重口径未对齐",
        f"含分公司/办事处标记   : {d['branch_rows']}   <- 是否与总公司合并未拍板",
        f"两个键都不可用        : {d['both_keys_missing']}",
        "",
        f"手机号重复行数        : {d['phone_duplicate_rows']}",
        f"公司名重复行数        : {d['company_duplicate_rows']}",
        f"地域缺失              : {d['region_unknown']}",
        f"地域不在三个大区范围内: {d['region_out_of_scope']}",
        "=" * 68,
        "结论：以上仅为体检结果。是否就地清洗属于不可逆动作，需业务先拍板、并先做备份。",
    ]
    return "\n".join(lines)
