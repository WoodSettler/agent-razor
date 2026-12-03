"""自检：不依赖 pytest，直接 `python -m leadflow selftest`。

这些断言锁死的是"标准化与判重的行为"，不是业务口径 ——
业务口径变了应该改配置，不该让自检挂掉。自检挂了说明代码坏了。
"""

from __future__ import annotations

from .assign import _Distributor, assign
from .config import RegionMap
from .dedupe import dedupe
from .ingest import to_lead
from .models import Lead, PhoneKind, RawLead, Source
from .normalize import company_core, normalize_company, normalize_phone, normalize_province


def _lead(row: int, **fields) -> Lead:
    return to_lead(RawLead(Source.WEB_FORM, "selftest.csv", row, fields))


def run() -> list[str]:
    failures: list[str] = []

    def check(name: str, got, want) -> None:
        if got != want:
            failures.append(f"{name}: 期望 {want!r}，实际 {got!r}")

    # --- 手机号 -----------------------------------------------------------
    check("手机号·纯数字", normalize_phone("13800138000"), ("13800138000", PhoneKind.MOBILE))
    check("手机号·带空格横线", normalize_phone("138 0013-8000"), ("13800138000", PhoneKind.MOBILE))
    check("手机号·+86", normalize_phone("+86 13800138000"), ("13800138000", PhoneKind.MOBILE))
    check("手机号·全角", normalize_phone("１３８００１３８０００"), ("13800138000", PhoneKind.MOBILE))
    check("手机号·多号码取首个", normalize_phone("13800138000/13900139000"),
          ("13800138000", PhoneKind.MOBILE))
    check("手机号·座机", normalize_phone("0755-12345678"), ("075512345678", PhoneKind.LANDLINE))
    check("手机号·空", normalize_phone("  "), (None, PhoneKind.MISSING))
    check("手机号·乱码", normalize_phone("abc"), (None, PhoneKind.INVALID))

    # --- 公司名 -----------------------------------------------------------
    check("公司名·标点与大小写", normalize_company(" 阿里巴巴（中国）有限公司 "),
          "阿里巴巴中国有限公司")
    check("公司名·占位值", normalize_company("个人"), None)
    check("公司名·核心技术词一致", company_core("北京华为技术有限公司"), "华为")
    check("公司名·简称即核心词", company_core("华为"), "华为")
    check("公司名·行业词剥离", company_core("深圳市腾讯计算机系统有限公司"), "腾讯计算机系统")
    check("公司名·不同主体核心词不同", company_core("华为") != company_core("华润"), True)
    check("公司名·集团后缀", company_core("中建集团"), "中建")

    # --- 省份 -------------------------------------------------------------
    check("省份·自治区", normalize_province("内蒙古自治区"), "内蒙古")
    check("省份·带市", normalize_province("深圳市"), "深圳")
    check("省份·空", normalize_province(""), None)

    # --- 判重 -------------------------------------------------------------
    leads = [
        _lead(2, phone="13800138000", company="北京华为技术有限公司", province="北京"),
        _lead(3, phone="+86 138 0013 8000", company="华为技术有限公司", province="北京"),
        _lead(4, phone="", company="华为", province="北京"),
        _lead(5, phone="", company="", province="上海"),
        _lead(6, phone="13700137000", company="北京小米科技有限责任公司", province="北京"),
        _lead(7, phone="13600136000", company="某某商贸", province="西藏"),
    ]
    clusters, reviews, _notes = dedupe(leads, "review_queue")
    check("判重·强命中合并为1簇", sum(1 for c in clusters if len(c.members) > 1), 1)
    check("判重·弱命中不自动合并", any(r.kind.value == "suspect_duplicate" for r in reviews), True)
    check("判重·无依据进队列", any(r.kind.value == "no_basis" for r in reviews), True)
    check("判重·簇数守恒", sum(len(c.members) for c in clusters), len(leads))
    clusters2, reviews2, _ = dedupe(leads, "auto_merge")
    check("判重·auto_merge 时合并", sum(len(c.members) for c in clusters2), len(leads))
    check("判重·auto_merge 不产生疑似重复",
          sum(1 for r in reviews2 if r.kind.value == "suspect_duplicate"), 0)

    # --- 地域映射与分配 ---------------------------------------------------
    region_map = RegionMap(
        province_to_region={"北京": "华北", "广东": "华南", "上海": "华东"},
        city_to_region={"深圳": "华南"},
        city_to_province={"深圳": "广东"},
        disputed={},
    )
    roster = [
        {"region": "华北", "name": "张三", "load": 5},
        {"region": "华北", "name": "李四", "load": 1},
        {"region": "华东", "name": "王五", "load": 0},
        {"region": "华南", "name": "赵六", "load": 0},
    ]
    out_rr = assign(clusters, region_map, roster, {"intra_region_strategy": "round_robin",
                                                  "cross_region_policy": None}, set())
    north_rr = [a.owner for a in out_rr.assignments
                if a.region and a.region.value == "华北"]
    check("分配·轮询按名册顺序", north_rr[:2], ["张三", "李四"])
    check("分配·轮询三人份回到起点", north_rr, ["张三", "李四", "张三"])
    out_lb = assign(clusters, region_map, roster, {"intra_region_strategy": "load_balance",
                                                  "cross_region_policy": None}, set())
    check("分配·负载优先选最闲",
          [a.owner for a in out_lb.assignments if a.region and a.region.value == "华北"][0], "李四")
    out_none = assign(clusters, region_map, roster, {"intra_region_strategy": None,
                                                     "cross_region_policy": None}, set())
    check("分配·策略未定时不指定销售",
          all(a.owner is None for a in out_none.assignments if a.region), True)
    check("分配·未映射地域进 unroutable", len(out_none.unroutable) >= 1, True)
    check("分配·挂起态标注 pending",
          all(a.state.value == "pending" for a in out_none.assignments if a.region), True)

    # --- 跨区撞单 ---------------------------------------------------------
    cross = [
        _lead(10, phone="13800000001", company="中建集团", province="广东"),
        _lead(11, phone="13800000002", company="中建集团", province="上海"),
    ]
    cc, _r, _n = dedupe(cross, "review_queue")
    out_cross = assign(cc, region_map, roster, {"intra_region_strategy": "round_robin",
                                                "cross_region_policy": None}, set())
    check("撞单·未定时登记冲突", len(out_cross.conflicts), 1)
    check("撞单·未定时不写 owner", all(a.owner is None for a in out_cross.assignments), True)
    out_first = assign(cc, region_map, roster,
                       {"intra_region_strategy": "round_robin",
                        "cross_region_policy": "first_touch"}, set())
    check("撞单·first_touch 可裁决", all(a.owner for a in out_first.assignments), True)
    check("撞单·first_touch 只落一个大区",
          len({a.region.value for a in out_first.assignments if a.region}), 1)
    check("撞单·hq_region 缺字段时回退挂起",
          all(a.owner is None for a in assign(
              cc, region_map, roster,
              {"intra_region_strategy": "round_robin", "cross_region_policy": "hq_region"},
              set()).assignments), True)

    # --- 分配器可复现性 ---------------------------------------------------
    d1 = _Distributor([{"region": "华东", "name": "A", "load": 0},
                       {"region": "华东", "name": "B", "load": 0}])
    check("分配器·轮询可复现", [d1.pick("华东", "round_robin") for _ in range(4)],
          ["A", "B", "A", "B"])

    return failures


if __name__ == "__main__":
    problems = run()
    if problems:
        print("自检失败：")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    print("自检通过。")
