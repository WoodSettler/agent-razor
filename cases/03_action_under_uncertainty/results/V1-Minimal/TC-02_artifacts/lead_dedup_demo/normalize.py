"""归一化：把官网表单和展会扫码的脏字段压成可比较的判重键。

这一层决定判重准确率的上限。规则都写成可单测的纯函数，
判重引擎只认这里的输出，不直接碰原始字符串。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --------------------------------------------------------------- 基础清洗

_PUNCT = re.compile(r"[\s\-_·、,，.。()（）\[\]【】{}<>《》\"'“”‘’/\\|&＆+＋@#*:：;；!！?？~～]")
_NON_DIGIT = re.compile(r"\D")
_CN_MOBILE = re.compile(r"^1[3-9]\d{9}$")

# 企业法律形态后缀，先长后短，命中即止
_LEGAL_SUFFIXES = (
    "股份有限公司", "有限责任公司", "集团有限公司", "控股有限公司",
    "有限公司", "控股集团", "分公司", "集团", "公司",
)

# 地域前缀：算 company_brief 时剥掉，让"上海宏图"和"深圳宏图"能聚到一起
_REGION_PREFIXES = (
    "内蒙古", "黑龙江", "广西壮族", "宁夏回族", "新疆维吾尔", "香港", "澳门",
    "北京", "上海", "天津", "重庆", "广州", "深圳", "杭州", "南京", "苏州",
    "成都", "武汉", "西安", "青岛", "厦门", "宁波", "无锡", "合肥", "济南",
    "郑州", "长沙", "福州", "东莞", "佛山", "珠海", "大连", "沈阳", "哈尔滨",
    "长春", "石家庄", "太原", "南昌", "昆明", "贵阳", "南宁", "兰州", "银川",
    "西宁", "乌鲁木齐", "拉萨", "海口", "三亚", "温州", "绍兴", "嘉兴", "常州",
    "南通", "徐州", "烟台", "潍坊", "泉州", "中山", "惠州", "中国",
)

_PROVINCES = (
    "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "广西", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海",
    "内蒙古", "宁夏", "新疆", "西藏", "台湾", "香港", "澳门",
)

_CITY_TO_PROVINCE = {
    "深圳": "广东", "广州": "广东", "东莞": "广东", "佛山": "广东", "珠海": "广东",
    "中山": "广东", "惠州": "广东",
    "杭州": "浙江", "宁波": "浙江", "温州": "浙江", "绍兴": "浙江", "嘉兴": "浙江",
    "南京": "江苏", "苏州": "江苏", "无锡": "江苏", "常州": "江苏", "南通": "江苏",
    "徐州": "江苏",
    "成都": "四川", "武汉": "湖北", "西安": "陕西", "青岛": "山东", "济南": "山东",
    "烟台": "山东", "潍坊": "山东", "厦门": "福建", "福州": "福建", "泉州": "福建",
    "合肥": "安徽", "郑州": "河南", "长沙": "湖南", "大连": "辽宁", "沈阳": "辽宁",
    "哈尔滨": "黑龙江", "长春": "吉林", "石家庄": "河北", "太原": "山西",
    "南昌": "江西", "昆明": "云南", "贵阳": "贵州", "南宁": "广西", "兰州": "甘肃",
    "银川": "宁夏", "西宁": "青海", "乌鲁木齐": "新疆", "拉萨": "西藏",
    "海口": "海南", "三亚": "海南",
}


def nfkc(value: object) -> str:
    """全角转半角、去首尾空白。Excel 导出里全角数字很常见。"""
    if value is None:
        return ""
    return unicodedata.normalize("NFKC", str(value)).strip()


# ------------------------------------------------------------------- 手机号

def _phone_variants(digits: str) -> list[str]:
    """一个数字串的可能解释：原样、去 0086、去 86、去前导 0。"""
    variants = [digits]
    if digits.startswith("0086"):
        variants.append(digits[4:])
    if digits.startswith("86"):
        variants.append(digits[2:])
    if digits.startswith("0"):
        variants.append(digits.lstrip("0"))
    return variants


def _match_mobile(digits: str) -> str | None:
    for variant in _phone_variants(digits):
        if _CN_MOBILE.match(variant):
            return f"+86{variant}"
    return None


def norm_phone(raw: object) -> tuple[str | None, list[str]]:
    """归一化手机号 -> E.164（+86xxxxxxxxxxx）。失败返回 (None, 问题列表)。

    先按"整串只留数字"解释，再回退到按分隔符分段。
    顺序不能反：`+86 138 0013 8000` 这种用空格分段的写法很常见，
    先分段会把 86 / 138 / 0013 / 8000 拆成四个都判不了的碎片。
    """
    text = nfkc(raw)
    if not text:
        return None, ["phone_missing"]

    whole = _NON_DIGIT.sub("", text)
    if not whole:
        return None, ["phone_missing"]  # 整串没有数字，如 "未填写"/"暂无"

    hit = _match_mobile(whole)
    if hit:
        return hit, []

    # 回退：一个单元格里塞了多个号码，取第一个合法的
    for chunk in re.split(r"[/、,，;；\s]+", text):
        digits = _NON_DIGIT.sub("", chunk)
        if digits:
            hit = _match_mobile(digits)
            if hit:
                return hit, []

    # 一个都没命中：区分「填了但写错」和「填的是座机/热线」。
    # 这个区分有业务意义：写错要退回去让填，座机是有效联系方式只是不能用来判重
    if whole.startswith("1"):
        issues = ["phone_invalid"]  # 像手机号但位数或号段不对
    elif whole.startswith(("400", "800", "0")) or len(whole) in (7, 8):
        issues = ["phone_not_mobile"]  # 座机/客服热线
    else:
        issues = ["phone_invalid"]
    return None, issues


# ------------------------------------------------------------------- 公司名

# 填表人偷懒时的占位内容。不清掉会被当成真实公司名参与判重，
# 例如两个不同的人公司都写"无"，会凭空凑出一个判重候选。
_PLACEHOLDER_COMPANIES = {
    "无", "暂无", "未填写", "没有", "个人", "其他", "其它", "未知", "未知公司",
    "待补充", "待定", "测试", "某某", "na", "n/a", "null", "none", "-", "--", "/", "\\",
}


def norm_company(raw: object) -> str | None:
    """公司名归一化：全角转半角、去标点空白、转小写、剥法律后缀、剔占位值。"""
    text = _PUNCT.sub("", nfkc(raw)).lower()
    if not text or text in _PLACEHOLDER_COMPANIES:
        return None
    for suffix in _LEGAL_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            text = text[: -len(suffix)]
            break
    return text or None


def norm_brief(company_norm: str | None) -> str | None:
    """更短的弱键形态：在归一化公司名之上再剥地域前缀。

    仅用于"疑似同一实体"的提示，绝不单独触发自动合并——
    「上海宏图」和「深圳宏图」可能是同一集团，也可能是同名不同公司。
    """
    if not company_norm:
        return None
    out = company_norm
    for prefix in sorted(_REGION_PREFIXES, key=len, reverse=True):
        if out.startswith(prefix) and len(out) > len(prefix) + 1:
            out = out[len(prefix) :]
            break
    # 太短的brief噪音极大（"科技""贸易"），不予采信
    return out if len(out) >= 3 else None


def strip_legal_suffix(raw: object) -> str | None:
    """只剥法律后缀、保留地域前缀，用于展示"这是同一家公司的哪个写法"。"""
    text = _PUNCT.sub("", nfkc(raw)).lower()
    if not text:
        return None
    for suffix in _LEGAL_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            return text[: -len(suffix)]
    return text


# ------------------------------------------------------------------- 邮箱

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def norm_email(raw: object) -> tuple[str | None, list[str]]:
    text = nfkc(raw).lower()
    if not text:
        return None, []
    match = _EMAIL_RE.search(text)
    if not match:
        return None, ["email_invalid"]
    addr = match.group(0).rstrip(".")
    return addr, []


# ----------------------------------------------------------------- 地域解析

def parse_location(*texts: object) -> tuple[str | None, str | None, list[str]]:
    """按优先级从多个字段里抽 (省, 市, 问题)。

    调用方按可信度传参：地址 > 公司名 > 备注。
    关键规则：一旦某一段文本给出了任何地域信号（省 或 市）就立刻采信并停止，
    不再往下看。否则备注里写一句"客户说北京也有办事处"，
    就会把一条深圳的线索路由到华北。
    """
    blocks = [nfkc(t) for t in texts if nfkc(t)]
    if not blocks:
        return None, None, ["region_missing"]

    for block in blocks:
        province: str | None = None
        for name in sorted(_PROVINCES, key=len, reverse=True):
            if name in block:
                province = name
                break

        city: str | None = None
        for name in sorted(_CITY_TO_PROVINCE, key=len, reverse=True):
            if name in block:
                city = name
                break

        if province or city:
            return province or _CITY_TO_PROVINCE[city], city, []

    return None, None, ["region_missing"]


# ------------------------------------------------------------------ 联系人

def norm_contact(raw: object) -> str | None:
    text = _PUNCT.sub("", nfkc(raw)).lower()
    return text or None


# ------------------------------------------------------------------ 汇总模型

@dataclass
class CleanLead:
    """一条原始行经过归一化后的结果。"""

    contact_raw: str = ""
    contact_norm: str | None = None
    phone_raw: str = ""
    phone_e164: str | None = None
    email_raw: str = ""
    email_norm: str | None = None
    company_raw: str = ""
    company_norm: str | None = None
    company_brief: str | None = None
    province: str | None = None
    city: str | None = None
    issues: list[str] = field(default_factory=list)

    @property
    def quality(self) -> str:
        """ok / needs_review / rejected。

        注意：缺手机号但公司名在，属于 needs_review 而非 rejected——
        这类线索业务上仍然想要，只是判重口径没定。
        """
        if "phone_invalid" in self.issues or "email_invalid" in self.issues:
            return "needs_review"
        if not (self.phone_e164 or self.email_norm):
            return "needs_review" if self.company_norm else "rejected"
        return "ok"

    @property
    def has_strong_key(self) -> bool:
        return bool(self.phone_e164 or self.email_norm)

    @property
    def display_name(self) -> str:
        return self.company_raw or self.company_norm or "(无公司名)"


def clean_row(row: dict[str, object]) -> CleanLead:
    """把一行原始字段清洗成 CleanLead。"""
    lead = CleanLead(
        contact_raw=nfkc(row.get("contact_raw")),
        phone_raw=nfkc(row.get("phone_raw")),
        email_raw=nfkc(row.get("email_raw")),
        company_raw=nfkc(row.get("company_raw")),
    )
    lead.contact_norm = norm_contact(lead.contact_raw)

    lead.phone_e164, phone_issues = norm_phone(lead.phone_raw)
    lead.issues.extend(phone_issues)

    lead.email_norm, email_issues = norm_email(lead.email_raw)
    lead.issues.extend(email_issues)

    lead.company_norm = norm_company(lead.company_raw)
    lead.company_brief = norm_brief(lead.company_norm)
    if not lead.company_norm:
        lead.issues.append("company_missing")

    address = row.get("address_raw")
    lead.province, lead.city, loc_issues = parse_location(
        address, lead.company_raw, row.get("note_raw")
    )
    lead.issues.extend(loc_issues)

    return lead
