"""字段归一化：只做确定性清洗与校验，不做模糊匹配、不做业务猜测。

原则：归一化只能"减少写法差异"，不能"补充信息"。
  138-0013-8000 / +86 138 0013 8000 / １３８００１３８０００  -> 同一个手机号（可自动判重）
  "上海云枢科技有限公司" / "上海云枢科技（上海）有限公司"        -> 归一化后相同（可自动判重）
  "华为"（简称、无手机号）                                     -> 不可自动判重，转人工
  "北京鼎盛集团有限公司上海分公司" vs "...集团有限公司"          -> 不自动合并，转人工并给出候选
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

# --------------------------------------------------------------------------
# 手机号
# --------------------------------------------------------------------------
def normalize_phone(raw: Optional[str]) -> tuple[Optional[str], bool]:
    """返回 (11 位手机号 或 None, 是否有效)。

    座机、工号、乱码一律返回 (None, False)：它们不是"空的手机号"，
    而是"填了但不可用于判重"的值，必须保留原值让业务看到。
    """
    if raw is None:
        return None, False
    s = unicodedata.normalize("NFKC", str(raw)).strip()
    if not s:
        return None, False
    digits = re.sub(r"\D", "", s)
    if not digits:
        return None, False
    if digits.startswith("0086"):
        digits = digits[4:]
    if digits.startswith("86") and len(digits) == 13:
        digits = digits[2:]
    if len(digits) == 11 and digits[0] == "1" and digits[1] in "3456789":
        return digits, True
    return None, False


# --------------------------------------------------------------------------
# 公司名
# --------------------------------------------------------------------------
# 长后缀在前，第一个命中即最长匹配
LEGAL_SUFFIXES: tuple[str, ...] = (
    "股份有限公司",
    "有限责任公司",
    "集团有限公司",
    "有限公司",
    "集团",
    "公司",
    "有限",
)

BRANCH_MARKERS: tuple[str, ...] = ("分公司", "子公司", "办事处", "分店", "事业部")

# 地域词：只用于提取"核心词"作为人工复核提示，不参与自动判重
REGION_WORDS: tuple[str, ...] = (
    "中国", "中华", "华东", "华南", "华北", "华中", "西南", "西北", "东北",
    "北京", "上海", "天津", "重庆", "广州", "深圳", "杭州", "南京", "苏州",
    "成都", "武汉", "西安", "东莞", "广东", "江苏", "浙江", "山东",
    "福建", "江西", "安徽", "广西", "海南", "河北", "山西", "内蒙古", "四川",
)

_BRACKET = re.compile(r"[（(【\[][^）)】\]]{0,24}[）)】\]]")
_PUNCT = re.compile(r"[\s\-_/\\·、,，。.;；:：'\"“”‘’+*#&＆]+")


@dataclass(frozen=True)
class CompanyKeys:
    norm: str          # 参与自动判重的键（保留分公司标记，因此总/分公司不会自动合并）
    core: str          # 去掉地域词的核心词，仅作人工复核提示
    head: str          # 去掉分公司标记后的总公司键，仅用于提示"总/分公司关系"
    is_shortname: bool  # 原文没有法人后缀 -> 简称
    is_branch: bool     # 含分公司/办事处等标记
    text: str           # 归一化后的完整字符串（用于展示与比对）


def company_keys(raw: Optional[str]) -> CompanyKeys:
    empty = CompanyKeys("", "", "", False, False, "")
    if raw is None:
        return empty
    s = unicodedata.normalize("NFKC", str(raw)).strip()
    if not s:
        return empty
    s = _BRACKET.sub("", s)          # "上海云枢科技（上海）有限公司" -> "上海云枢科技有限公司"
    s = s.lower()
    s = _PUNCT.sub("", s)
    if not s:
        return empty

    # 1) 分公司标记：切掉标记及之后的内容
    branch_idx = min(
        (i for i in (s.find(m) for m in BRANCH_MARKERS) if i > 0),
        default=-1,
    )
    is_branch = branch_idx > 0
    base = s[:branch_idx] if is_branch else s

    # 1b) 分公司常写成"上海分公司/广东分公司"，切完还剩一个尾部地域词，去掉它
    #     （只在尾部，且不会把"XX科技"这类正常结尾误伤）
    changed = True
    while changed and is_branch:
        changed = False
        for w in sorted(REGION_WORDS, key=len, reverse=True):
            if base.endswith(w) and len(base) > len(w) + 1:
                base = base[: -len(w)]
                changed = True
                break

    # 2) 法人后缀：从基名尾部去掉最长的那个
    has_suffix = any(base.endswith(x) for x in LEGAL_SUFFIXES)
    stripped = base
    for x in LEGAL_SUFFIXES:
        if stripped.endswith(x) and len(stripped) > len(x):
            stripped = stripped[: -len(x)]
            break

    # 3) 核心词：再去掉开头的地域词
    core = stripped
    for w in REGION_WORDS:
        if core.startswith(w) and len(core) > len(w) + 1:
            core = core[len(w):]
            break

    return CompanyKeys(
        # 分公司保留完整串（总公司与分公司不自动合并）；
        # 非分公司用去后缀的基名做键，这样"XX集团有限公司"和"XX集团"能自动判为同一家。
        norm=s if is_branch else stripped,
        core=core,
        head=stripped,             # 总公司键
        is_shortname=not has_suffix,
        is_branch=is_branch,
        text=s,
    )


def has_branch_marker(raw: Optional[str]) -> bool:
    return company_keys(raw).is_branch


def has_group_marker(raw: Optional[str]) -> bool:
    """集团客户：撞单仲裁的重点对象（同一集团可能被两个大区同时跟进）。"""
    if not raw:
        return False
    return "集团" in unicodedata.normalize("NFKC", str(raw))


def clean_text(raw: Optional[str]) -> str:
    if raw is None:
        return ""
    return unicodedata.normalize("NFKC", str(raw)).strip()
