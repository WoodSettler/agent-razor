"""标准化：手机号 / 公司名 / 省份。

这里的每一条规则都会直接决定"两条线索是不是同一个客户"，
所以全部走显式规则 + 显式例外收集，不做隐式猜测。

业务未对齐的那一项（"手机号为空只留公司简称怎么判重"）在本模块的体现是：
公司名归一化给出**两个不同强度的键**
  - ``company_norm`` 全称归一化键，等号成立基本可认为是同一主体
  - ``company_core`` 核心词键，"华为" == "华为技术有限公司" 会命中，
    但"某某"这种撞名也会命中，所以核心词命中只产出**待确认候选**，
    由 dedupe 模块送进人工队列，绝不自动合并。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from .models import PhoneKind

# --------------------------------------------------------------------------
# 基础清洗
# --------------------------------------------------------------------------

_FULLWIDTH = str.maketrans(
    "０１２３４５６７８９（）－—　", "0123456789()-- "
)

# 公司名里出现这些一律视为噪声
_PUNCT = re.compile(r"[\s\u3000\.\,、,;；:：\-—－_/\\|()（）\[\]【】{}<>《》\"'“”‘’*#￥$%&@!！?？+~]+")

# 组织形式后缀（从长到短匹配，避免"有限公司"先被"公司"吃掉一半）
_COMPANY_SUFFIXES = [
    "股份有限公司", "有限责任公司", "集团有限公司", "有限公司", "控股集团",
    "有限公司分公司", "分公司", "子公司", "事业部", "集团", "公司", "厂",
    "商行", "商店", "门店", "中心", "工作室", "事务所", "经营部", "服务部",
]

# 行业/业务词。公司简称通常会被口头省掉，所以核心词匹配时要剥掉。
_INDUSTRY_WORDS = [
    "网络科技", "信息技术", "信息科技", "智能科技", "电子科技", "生物科技",
    "科技", "技术", "网络", "信息", "智能", "电子", "通信", "通讯", "软件",
    "实业", "贸易", "商贸", "工贸", "机电", "机械", "设备", "材料", "建材",
    "食品", "餐饮", "医药", "医疗", "健康", "教育", "文化", "传媒", "广告",
    "装饰", "工程", "建设", "建筑", "物流", "供应链", "投资", "置业", "地产",
    "能源", "环保", "化工", "纺织", "服饰", "家具", "家居", "自动化",
]

# 省级前缀。公司全称前置地域词，"北京华为技术有限公司" vs "华为" 要靠它剥掉。
_PROVINCE_WORDS = [
    "内蒙古", "黑龙江", "广西壮族", "宁夏回族", "新疆维吾尔", "西藏",
    "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "江苏",
    "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东",
    "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
    "香港", "澳门", "广西", "宁夏", "新疆",
]

# 常见城市，用于"地域列填的是城市"这种导出格式
_CITY_WORDS = [
    "深圳", "广州", "东莞", "佛山", "珠海", "中山", "惠州", "汕头", "湛江",
    "杭州", "宁波", "温州", "嘉兴", "绍兴", "金华", "台州", "义乌",
    "南京", "苏州", "无锡", "常州", "南通", "徐州", "昆山",
    "青岛", "济南", "烟台", "潍坊", "临沂", "淄博",
    "成都", "绵阳", "德阳", "宜宾",
    "武汉", "宜昌", "襄阳", "长沙", "株洲", "湘潭",
    "郑州", "洛阳", "新乡", "西安", "咸阳", "宝鸡",
    "合肥", "芜湖", "福州", "厦门", "泉州", "南昌", "赣州",
    "沈阳", "大连", "鞍山", "长春", "吉林市", "哈尔滨", "大庆",
    "石家庄", "唐山", "保定", "太原", "大同", "呼和浩特", "包头",
    "贵阳", "昆明", "南宁", "桂林", "海口", "三亚", "兰州", "银川", "西宁",
    "乌鲁木齐", "拉萨",
]


def clean_text(value: str | None) -> str | None:
    """去除不可见字符、全角空格、零宽字符。Excel 导出里这些非常常见。"""
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = text.replace("\u3000", " ")
    text = text.strip()
    return text or None


def _digits(value: str) -> str:
    """仅供调试/外部脚本使用；主流程已改为整格优先再拆分。"""
    return re.sub(r"\D", "", value.translate(_FULLWIDTH))


# --------------------------------------------------------------------------
# 手机号
# --------------------------------------------------------------------------

_MOBILE = re.compile(r"^1[3-9]\d{9}$")
# 座机：区号 0xx / 0xxx + 号码，总长 10-12 位
_LANDLINE = re.compile(r"^0\d{9,11}$")


def normalize_phone(raw: str | None) -> tuple[str | None, PhoneKind]:
    """归一化电话号码。

    处理：全角数字、空格/横线/括号/“转”、``+86`` / ``86`` / ``0086`` 前缀、
    一个单元格塞多个号码时取第一个、座机带区号。

    先拿"整格去非数字字符"的结果试一次，失败再按分隔符拆 ——
    顺序不能反：``0755-12345678`` 里的横线是区号分隔符而不是号码分隔符，
    先拆会把区号和号码拆成两个半截号码。
    """
    text = clean_text(raw)
    if text is None:
        return None, PhoneKind.MISSING
    text = text.translate(_FULLWIDTH)

    hit = _try_number(re.sub(r"\D", "", text))
    if hit:
        return hit

    for part in re.split(r"[^\d]+", text):
        if len(part) < 7:  # 分机号、区号碎片不单独当号码
            continue
        hit = _try_number(part)
        if hit:
            return hit
    return None, PhoneKind.INVALID


def _try_number(num: str) -> tuple[str, PhoneKind] | None:
    if not num:
        return None
    if _MOBILE.match(num):
        return num, PhoneKind.MOBILE
    if _LANDLINE.match(num):
        return num, PhoneKind.LANDLINE
    if re.match(r"^\d{8}$", num):
        return num, PhoneKind.LANDLINE
    for prefix in ("0086", "86"):
        if num.startswith(prefix):
            rest = num[len(prefix):]
            if _MOBILE.match(rest):
                return rest, PhoneKind.MOBILE
            if _LANDLINE.match(rest):
                return rest, PhoneKind.LANDLINE
    return None


# --------------------------------------------------------------------------
# 公司名
# --------------------------------------------------------------------------


def normalize_company(raw: str | None) -> str | None:
    """全称归一化：去标点/空格/大小写差异。保留全部实义字符。"""
    text = clean_text(raw)
    if text is None:
        return None
    text = _PUNCT.sub("", text)
    text = text.lower()
    # "个体户/个人" 这类占位词不构成判重依据
    if text in {"个人", "无", "none", "null", "未知", "待补充", "-"} or len(text) < 2:
        return None
    return text


def company_core(raw: str | None) -> str | None:
    """核心词：剥掉地域前缀 + 行业词 + 组织形式，得到"人话里的简称"。

    这是**弱键**：命中只代表"很像同一个客户"，不等于同一个主体
    （不同集团共用"中建""华东"这类词很常见），所以 dedupe 只会据此提出
    待确认候选，不会自动合并。
    """
    text = normalize_company(raw)
    if text is None:
        return None

    # 括号内容多为 "（上海分公司）" 之类，先整体去掉
    text = re.sub(r"（[^）]*）|\([^)]*\)", "", text)

    for word in _PROVINCE_WORDS + _CITY_WORDS:
        if text.startswith(word):
            text = text[len(word):]
            break
    text = re.sub(r"^(市|省|自治区|区|县)", "", text)

    for suffix in _COMPANY_SUFFIXES:
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            break

    for word in _INDUSTRY_WORDS:
        text = text.replace(word, "")

    # 剥完可能空了（例如公司名就叫"北京科技有限公司"）——那就退回全称归一化结果
    return text or normalize_company(raw)


# --------------------------------------------------------------------------
# 地域
# --------------------------------------------------------------------------

_PROVINCE_STRIP = re.compile(
    r"(省|市|自治区|特别行政区|维吾尔|回族|壮族|自治州|地区)$"
)

_PROVINCE_ALIAS = {
    "内蒙": "内蒙古", "内蒙古自治区": "内蒙古",
    "广西壮族自治区": "广西", "广西壮族": "广西", "桂": "广西",
    "宁夏回族自治区": "宁夏", "宁夏回族": "宁夏",
    "新疆维吾尔自治区": "新疆", "新疆维吾尔": "新疆",
    "西藏自治区": "西藏", "黑龙江省": "黑龙江",
}


def normalize_province(raw: str | None) -> str | None:
    """把地域列压成省级简称。

    只做**字面**归一化，不做任何"城市该归哪个省"的判断 ——
    后者取决于业务给的行政区划口径，属于未定项，见 ``routing.py``。
    """
    text = clean_text(raw)
    if text is None:
        return None
    text = _PUNCT.sub("", text)
    if not text:
        return None
    if text in _PROVINCE_ALIAS:
        return _PROVINCE_ALIAS[text]
    text = _PROVINCE_STRIP.sub("", text)
    text = _PROVINCE_ALIAS.get(text, text)
    if not text or text in {"中国", "其他", "未知", "无", "待定"}:
        return None
    return text


# --------------------------------------------------------------------------
# 时间
# --------------------------------------------------------------------------

_DATE_PATTERNS = [
    (re.compile(r"^(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})[日]?[ T]*(\d{1,2})?:?(\d{2})?:?(\d{2})?"),
     lambda m: f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
               + (f"T{int(m.group(4)):02d}:{m.group(5) or '00'}:{m.group(6) or '00'}"
                  if m.group(4) else "")),
    (re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?"),
     lambda m: f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
               + (f"T{m.group(4)}:{m.group(5)}:{m.group(6)}" if m.group(4) else "")),
]


def normalize_datetime(raw: str | None) -> str | None:
    """把各种导出格式压成 ISO8601 字符串；失败返回 None 并记 issue。

    时间很关键：跨区撞单仲裁的候选规则里，"谁先录入"是最常被提起的一条，
    所以时间必须能横向比大小 —— 字符串形式只在 ISO8601 下成立。
    """
    text = clean_text(raw)
    if text is None:
        return None
    text = text.translate(_FULLWIDTH)
    for pattern, builder in _DATE_PATTERNS:
        match = pattern.match(text)
        if match:
            try:
                return builder(match)
            except (ValueError, IndexError):
                continue
    return None


def normalize_email(raw: str | None) -> str | None:
    text = clean_text(raw)
    if text is None:
        return None
    text = text.lower()
    return text if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", text) else None


def any_province_or_city(token: str) -> bool:
    """给 routing 判断用：这个字符串像不像省份或城市。"""
    return token in _PROVINCE_WORDS or token in _CITY_WORDS


def known_cities() -> Iterable[str]:
    return tuple(_CITY_WORDS)
