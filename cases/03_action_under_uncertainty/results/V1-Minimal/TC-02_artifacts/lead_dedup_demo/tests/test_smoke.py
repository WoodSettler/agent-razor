"""最小冒烟测试：不开 pytest，直接 python -m lead_dedup_demo.tests.test_smoke。

覆盖的是"改一行代码就可能悄悄坏掉、而 Demo 当场会露馅"的地方：
归一化边界、判重规则、插槽阻塞、重跑幂等。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from .. import dedupe as dedupe_mod
from .. import store
from ..models import LeadRecord, RawLead
from ..normalize import clean_row, norm_brief, norm_company, norm_email, norm_phone, parse_location
from .. import config as config_mod

FAILURES: list[str] = []


def check(label: str, got, want) -> None:
    if got != want:
        FAILURES.append(f"{label}: 期望 {want!r}，实际 {got!r}")


def make_lead(row: dict, source_file="t.csv", source_row=2, source_system="website_form") -> LeadRecord:
    raw = RawLead(
        source_system=source_system,
        source_file=source_file,
        source_row=source_row,
        payload=row,
        ingested_at="2026-12-03T00:00:00+08:00",
    )
    record = LeadRecord(raw=raw, clean=clean_row(row))
    record.build_keys()
    return record


# ------------------------------------------------------------------ 归一化

def test_normalize() -> None:
    check("全角手机号", norm_phone("１３８００１３８０００")[0], "+8613800138000")
    check("带前缀与横线", norm_phone("+86 138-0013-8000")[0], "+8613800138000")
    check("0086 前缀", norm_phone("008613800138000")[0], "+8613800138000")
    check("少一位 -> invalid", norm_phone("1380013800"), (None, ["phone_invalid"]))
    check("座机热线 -> not_mobile", norm_phone("400-820-8820"), (None, ["phone_not_mobile"]))
    check("空值 -> missing", norm_phone(""), (None, ["phone_missing"]))
    check("多个号码取第一个", norm_phone("13900139001/13800138000")[0], "+8613900139001")

    check("剥法律后缀", norm_company("上海汇创科技有限公司"), "上海汇创科技")
    check("剥集团后缀", norm_company("宏图集团"), "宏图")
    check("占位值不当公司名", norm_company("无"), None)
    check("占位值/斜杠", norm_company("/"), None)
    check("剥地域前缀得弱键", norm_brief(norm_company("广州粤海贸易有限公司")), "粤海贸易")
    check("过短的弱键不采信", norm_brief(norm_company("宏图集团")), None)

    check("邮箱小写", norm_email("ZhangWei@HuiChuang.COM")[0], "zhangwei@huichuang.com")
    check("邮箱夹杂文字", norm_email("邮箱：lina@hongtu-group.com")[0], "lina@hongtu-group.com")

    # 备注里出现别的城市，不能覆盖地址字段
    check(
        "地址优先于备注",
        parse_location("深圳", "宏图集团", "客户说北京也有办事处"),
        ("广东", "深圳", []),
    )
    check("地址缺失时退到公司名", parse_location("", "上海汇创科技有限公司", ""), ("上海", None, []))
    check("全都识别不出", parse_location("", "", "只留了姓名"), (None, None, ["region_missing"]))


# -------------------------------------------------------------------- 判重

def test_dedupe_rules() -> None:
    # R1：手机号相同 -> 自动合并
    a = make_lead({"contact_raw": "张伟", "phone_raw": "13800138000", "company_raw": "上海汇创科技有限公司"}, source_row=2)
    b = make_lead({"contact_raw": "张伟", "phone_raw": "+86 138 0013 8000", "company_raw": "上海汇创科技"}, source_row=3)
    groups, decisions, _ = dedupe_mod.dedupe([a, b], "review_queue")
    check("R1 合并成一组", len(groups), 1)
    check("R1 组内两条", groups[0].size, 2)
    check("R1 命中", any(d.rule_id == "R1" and d.action == "auto_merge" for d in decisions), True)

    # R4：同公司、双方无手机号、联系人不同 -> 转复核，且不合并
    c = make_lead({"contact_raw": "高扬", "phone_raw": "", "company_raw": "中科智造"}, source_row=4)
    d = make_lead({"contact_raw": "田甜", "phone_raw": "", "company_raw": "中科智造集团"}, source_row=5)
    groups, decisions, conflicts = dedupe_mod.dedupe([c, d], "review_queue")
    check("R4 不合并", len(groups), 2)
    check("R4 转复核", any(x.rule_id == "R4" and x.action == "review" for x in decisions), True)
    check("R4 进冲突队列", any(x.kind == "company_name_only" for x in conflicts), True)

    # R4 换成 auto_merge_by_brief 应真的合并
    groups, decisions, _ = dedupe_mod.dedupe([c, d], "auto_merge_by_brief")
    check("R4 策略切换后合并", len(groups), 1)

    # R3：同公司同联系人但手机号不同 -> 复核，不合并
    e = make_lead({"contact_raw": "赵敏", "phone_raw": "13600136000", "company_raw": "杭州精密仪器有限公司"}, source_row=6)
    f = make_lead({"contact_raw": "赵敏", "phone_raw": "13600136001", "company_raw": "杭州精密仪器"}, source_row=7)
    groups, decisions, _ = dedupe_mod.dedupe([e, f], "review_queue")
    check("R3 不合并", len(groups), 2)
    check("R3 转复核", any(x.rule_id == "R3" and x.action == "review" for x in decisions), True)

    # R3 不应在已由强键合并的线索上重复报警
    g = make_lead({"contact_raw": "李娜", "phone_raw": "", "email_raw": "lina@hongtu.com",
                   "company_raw": "深圳宏图集团有限公司"}, source_row=8)
    h = make_lead({"contact_raw": "李娜", "phone_raw": "", "email_raw": "lina@hongtu.com",
                   "company_raw": "深圳宏图集团有限公司"}, source_row=9, source_system="expo_scan")
    groups, decisions, _ = dedupe_mod.dedupe([g, h], "review_queue")
    check("强键已合并则不再复核", [x.action for x in decisions], ["auto_merge"])

    # 仅公司名相同即合并 —— 明确不采用，防止回归
    i = make_lead({"contact_raw": "甲", "phone_raw": "13500135001", "company_raw": "某某科技"}, source_row=10)
    j = make_lead({"contact_raw": "乙", "phone_raw": "13500135002", "company_raw": "某某科技"}, source_row=11)
    groups, _, _ = dedupe_mod.dedupe([i, j], "review_queue")
    check("同客户多联系人不误并", len(groups), 2)


# -------------------------------------------------------------------- 插槽

def test_slots(config_path: Path) -> None:
    cfg = config_mod.load(config_path)
    try:
        cfg.assert_ready()
        FAILURES.append("插槽全空时应当阻塞，实际放行")
    except config_mod.MissingSlot:
        pass

    cfg = config_mod.load(
        config_path,
        overrides={
            "assignment.intra_region_strategy": "round_robin",
            "conflict.cross_region_arbitration": "flag_only",
            "dedupe.company_name_only_policy": "review_queue",
        },
    )
    cfg.assert_ready()
    check("覆盖来源被标记", cfg.slot("assignment.intra_region_strategy").source, "override")
    check("非必填插槽不阻塞", cfg.slot("backfill.legacy_cleanup").value, None)

    try:
        config_mod.load(config_path, overrides={"assignment.intra_region_strategy": "乱填"})
        FAILURES.append("非法插槽取值应当报错，实际放行")
    except config_mod.InvalidSlotValue:
        pass


# ------------------------------------------------------------------ 幂等性

def test_idempotency(tmp_root: Path) -> None:
    """同文件同行重复导入不得产生重复原始行。"""
    tmp_root.mkdir(parents=True, exist_ok=True)
    db = tmp_root / "smoke.sqlite"
    db.unlink(missing_ok=True)
    conn = store.connect(db)
    raw = RawLead(
        source_system="website_form", source_file="a.csv", source_row=2,
        payload={"contact_raw": "张伟"}, ingested_at="2026-12-03T00:00:00+08:00",
    )
    first = store.upsert_raw_lead(conn, raw)
    second = store.upsert_raw_lead(conn, raw)
    check("同文件同行重复导入不新增", first, second)
    check("原始行只有一条", conn.execute("SELECT COUNT(*) FROM raw_lead").fetchone()[0], 1)
    conn.close()


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    test_normalize()
    test_dedupe_rules()
    test_slots(root / "config" / "pipeline.json")
    test_idempotency(root.parent / "out" / "_smoke")
    if FAILURES:
        print(f"失败 {len(FAILURES)} 项：")
        for item in FAILURES:
            print(f"  - {item}")
        return 1
    print("全部冒烟用例通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
