"""端到端与单元测试（只用标准库，python -m unittest 直接跑）。

覆盖的都是"这次演示要证明的点"：
  归一化是否稳定、判重是否只做有把握的合并、未拍板项是否真的不猜、重跑是否幂等。
"""
from __future__ import annotations

import shutil
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@contextmanager
def scratch():
    """工作区内的临时目录。

    刻意不用 tempfile.TemporaryDirectory：它在 Windows 上用 mkdtemp 以 0o700 建目录，
    在受限沙箱里建出来的目录随后连自己都列不出来（目录权限被改成只有属主可访问，
    沙箱进程被挡在外面），删也删不掉。这里用默认权限建，行为可控。
    """
    base = ROOT / ".test-scratch"
    base.mkdir(exist_ok=True)
    path = _mk_unique(base)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _mk_unique(base: Path) -> Path:
    for i in range(10000):
        candidate = base / f"case-{i:04d}"
        if not candidate.exists():
            candidate.mkdir()
            return candidate
    raise RuntimeError("无法在工作区创建临时目录")

from leadrouter.assign import Ledger, LoadBalanced, Rep, RoundRobin  # noqa: E402
from leadrouter.dedup import build_clusters  # noqa: E402
from leadrouter.models import Decision, RawLead, Region  # noqa: E402
from leadrouter.normalize import company_keys, normalize_phone  # noqa: E402
from leadrouter.pipeline import (  # noqa: E402
    ConfigUnresolved,
    build_master,
    load_config,
    normalize_lead,
    resolve_slots,
    run,
)
from leadrouter.routing import RegionRouter  # noqa: E402

CONFIG = ROOT / "config" / "demo.toml"


def row(row_no: int, source: str, **fields: str):
    """构造一条测试输入行：(行号, 来源, 规范字段)。"""
    return (row_no, source, fields)


# --------------------------------------------------------------------------
class TestNormalize(unittest.TestCase):
    def test_phone_variants(self):
        for text in ("13800138000", "+86 138-0013-8000", "138 0013 8000",
                     "0086-138-0013-8000", "１３８００１３８０００"):
            phone, ok = normalize_phone(text)
            self.assertTrue(ok, text)
            self.assertEqual(phone, "13800138000", text)

    def test_non_mobile_is_invalid_not_empty(self):
        for text in ("021-88886666", "12345", "abc"):
            phone, ok = normalize_phone(text)
            self.assertFalse(ok, text)
            self.assertIsNone(phone, text)
        self.assertEqual(normalize_phone("")[0], None)

    def test_company_fullname_variants_collapse(self):
        a = company_keys("上海云枢科技有限公司")
        b = company_keys("上海云枢科技（上海）有限公司")
        self.assertEqual(a.norm, b.norm)
        self.assertFalse(a.is_shortname)

    def test_shortname_detected(self):
        self.assertTrue(company_keys("华为").is_shortname)
        self.assertFalse(company_keys("华为技术有限公司").is_shortname)

    def test_group_and_legal_suffix_variants_collapse(self):
        self.assertEqual(
            company_keys("北京鼎盛集团有限公司").norm,
            company_keys("北京鼎盛集团").norm,
        )

    def test_branch_marker_and_head_office(self):
        branch = company_keys("北京鼎盛集团有限公司上海分公司")
        head = company_keys("北京鼎盛集团有限公司")
        self.assertTrue(branch.is_branch)
        self.assertEqual(branch.head, head.head)     # 能识别为同一总公司
        self.assertNotEqual(branch.norm, head.norm)  # 但键不同 -> 不自动合并


# --------------------------------------------------------------------------
class TestRouting(unittest.TestCase):
    def setUp(self):
        self.router = RegionRouter(load_config(CONFIG)["routing"])

    def test_province_match(self):
        self.assertEqual(self.router.resolve("广东省", "")[0], Region.SOUTH)

    def test_city_fallback_without_province(self):
        # 展会扫码只有城市：这是第一版跑通后才发现要补的映射
        self.assertEqual(self.router.resolve("", "深圳市")[0], Region.SOUTH)

    def test_out_of_scope_is_not_guessed(self):
        region, _basis, _confirmed = self.router.resolve("四川", "成都市")
        self.assertEqual(region, Region.OUT_OF_SCOPE)

    def test_missing_region(self):
        self.assertEqual(self.router.resolve("", "")[0], Region.UNKNOWN)


# --------------------------------------------------------------------------
class TestDedup(unittest.TestCase):
    def setUp(self):
        cfg = load_config(CONFIG)
        self.router = RegionRouter(cfg["routing"])
        self.dedup_cfg = cfg["dedup"]

    def _leads(self, rows):
        out = []
        for row_no, source, fields in rows:
            raw = RawLead(
                row_id=f"{source}#{row_no}",
                source=source,
                source_file=f"{source}.csv",
                row_no=row_no,
                payload=dict(fields),
            )
            out.append(normalize_lead(raw, dict(fields), self.router))
        return out

    def test_same_phone_across_sources_merges(self):
        leads = self._leads([
            row(2, "web_form", name="王强", phone="13900139000",
                company="广州海际贸易有限公司", province="广东", city="广州市"),
            row(2, "expo_scan", name="王强", phone="139-0013-9000",
                company="广州海际贸易", province="", city="广州市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        self.assertEqual(len(clusters), 1)
        master = build_master(clusters[0], clusters)
        self.assertEqual(master.decision, Decision.AUTO_MERGED)
        self.assertEqual(master.region, Region.SOUTH)

    def test_shortname_without_phone_goes_to_human(self):
        leads = self._leads([
            row(2, "web_form", name="李娜", phone="", company="华为",
                province="上海", city="上海市"),
            row(3, "web_form", name="陈磊", phone="13611112222",
                company="华为技术有限公司", province="北京", city="北京市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        self.assertEqual(len(clusters), 2)     # 不猜，不合并
        short = next(c for c in clusters if any(m.is_shortname for m in c.members))
        master = build_master(short, clusters)
        self.assertEqual(master.decision, Decision.MANUAL_REVIEW)
        self.assertTrue(master.candidates)
        self.assertEqual(master.candidates[0]["match_type"], "core_prefix")

    def test_branch_links_to_head_office_but_not_merged(self):
        leads = self._leads([
            row(2, "web_form", name="赵敏", phone="13700137000",
                company="北京鼎盛集团有限公司", province="北京", city="北京市"),
            row(3, "web_form", name="冯磊", phone="13200132000",
                company="北京鼎盛集团有限公司上海分公司", province="上海", city="上海市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        self.assertEqual(len(clusters), 2)
        branch = next(c for c in clusters if any(m.is_branch for m in c.members))
        master = build_master(branch, clusters)
        self.assertEqual(master.decision, Decision.MANUAL_REVIEW)
        self.assertEqual(master.candidates[0]["match_type"], "same_head_office")

    def test_cross_region_becomes_conflict_not_assignment(self):
        leads = self._leads([
            row(2, "web_form", name="孙倩", phone="13600136000",
                company="上海承泽信息技术有限公司", province="上海", city="上海市"),
            row(3, "expo_scan", name="孙倩", phone="13600136000",
                company="上海承泽信息技术有限公司", province="", city="深圳市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        master = build_master(clusters[0], clusters)
        self.assertEqual(master.decision, Decision.CONFLICT_HOLD)

    def test_transitive_merge_with_two_phones_downgrades(self):
        leads = self._leads([
            row(2, "web_form", name="A", phone="13100131000",
                company="某某科技有限公司", province="上海", city="上海市"),
            row(3, "web_form", name="B", phone="13100131000",
                company="某某科技有限公司", province="上海", city="上海市"),
            row(4, "web_form", name="C", phone="13200132000",
                company="某某科技有限公司", province="上海", city="上海市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        self.assertEqual(len(clusters), 1)
        master = build_master(clusters[0], clusters)
        self.assertEqual(master.decision, Decision.MANUAL_REVIEW)
        self.assertTrue(any("不同有效手机号" in r for r in master.review_reasons))

    def test_field_survivorship_keeps_source_of_each_field(self):
        leads = self._leads([
            row(2, "web_form", name="张伟", phone="13800138000",
                company="上海云枢科技有限公司", province="上海", city="上海市"),
            row(3, "expo_scan", name="张伟", phone="13800138000",
                company="上海云枢科技（上海）有限公司", province="上海", city="上海市"),
        ])
        clusters = build_clusters(leads, self.dedup_cfg, "manual_review")
        master = build_master(clusters[0], clusters)
        self.assertEqual(master.fields["phone"], "13800138000")
        self.assertTrue(master.field_sources["phone"])   # 每个字段都能追溯到具体行


# --------------------------------------------------------------------------
class TestUnresolvedSlots(unittest.TestCase):
    def test_refuses_without_demo_flag(self):
        cfg = load_config(CONFIG)
        with self.assertRaises(ConfigUnresolved):
            resolve_slots(cfg, demo_assumptions=False)

    def test_demo_flag_records_assumptions(self):
        cfg = load_config(CONFIG)
        slots, assumptions, missing = resolve_slots(cfg, demo_assumptions=True)
        self.assertEqual(slots["shortname_no_phone"], "manual_review")
        self.assertEqual(len(assumptions), len(missing))
        self.assertTrue(all("demo_fallback" in a["source"] for a in assumptions))

    def test_business_value_in_config_wins_over_fallback(self):
        cfg = load_config(CONFIG)
        cfg = {
            **cfg,
            "unresolved": {**cfg["unresolved"], "shortname_no_phone": "exact_shortname_merge"},
        }
        slots, assumptions, _missing = resolve_slots(cfg, demo_assumptions=True)
        self.assertEqual(slots["shortname_no_phone"], "exact_shortname_merge")
        self.assertNotIn("shortname_no_phone", [a["slot"] for a in assumptions])


# --------------------------------------------------------------------------
class TestAssignment(unittest.TestCase):
    def test_round_robin_cycles(self):
        with scratch() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.json")
            reps = [Rep("A", "华东"), Rep("B", "华东")]
            picked = [RoundRobin().pick("华东", reps, ledger).name for _ in range(4)]
            self.assertEqual(picked, ["A", "B", "A", "B"])

    def test_load_balanced_picks_lightest(self):
        with scratch() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.json")
            reps = [Rep("A", "华东", 12), Rep("B", "华东", 5)]
            self.assertEqual(LoadBalanced().pick("华东", reps, ledger).name, "B")

    def test_ledger_reuse_is_idempotent(self):
        with scratch() as tmp:
            path = Path(tmp) / "ledger.json"
            ledger = Ledger.load(path)
            ledger.record("C123", "华东-销售A")
            ledger.save()
            self.assertEqual(Ledger.load(path).existing("C123"), "华东-销售A")


# --------------------------------------------------------------------------
class TestEndToEnd(unittest.TestCase):
    def test_full_run_is_dry_run_and_repeatable(self):
        with scratch() as tmp:
            tmp_path = Path(tmp)
            state = tmp_path / "state.json"
            out1 = tmp_path / "out1"
            out2 = tmp_path / "out2"

            r1 = run(CONFIG, out1, demo_assumptions=True, reset_state=True, state_path=state)
            r2 = run(CONFIG, out2, demo_assumptions=True, state_path=state)

            self.assertEqual(r1["manifest"]["counts"]["raw_rows"], 17)
            self.assertEqual(r1["manifest"]["crm_mode"], "dry_run")
            self.assertGreaterEqual(r1["manifest"]["counts"]["conflict_hold"], 1)
            # 同一份输入重跑：分配结果不变（幂等），不会把线索改派给别人
            self.assertEqual(
                [a.rep for a in r1["assignments"]],
                [a.rep for a in r2["assignments"]],
            )
            for name in ("dedup_report.csv", "review_queue.csv", "conflict_queue.csv",
                         "assignment.csv", "crm_payload.ndjson", "run_manifest.json",
                         "summary.txt"):
                self.assertTrue((out1 / name).exists(), name)

    def test_strategy_switch_changes_result(self):
        with scratch() as tmp:
            tmp_path = Path(tmp)
            rr = run(CONFIG, tmp_path / "rr", demo_assumptions=True, reset_state=True,
                     strategy_override="round_robin", state_path=tmp_path / "s1.json")
            lb = run(CONFIG, tmp_path / "lb", demo_assumptions=True, reset_state=True,
                     strategy_override="load_balanced", state_path=tmp_path / "s2.json")
            self.assertEqual(rr["manifest"]["strategy"], "round_robin")
            self.assertEqual(lb["manifest"]["strategy"], "load_balanced")
            # 华东负载 12 / 5 -> 负载策略下华东新线索都该落到销售B
            east = [a.rep for a in lb["assignments"] if str(a.region) == "华东"]
            self.assertTrue(east)
            self.assertTrue(all(rep == "华东-销售B" for rep in east), east)

    def test_http_crm_writer_refuses(self):
        from leadrouter.crm import HttpCrmWriter

        writer = HttpCrmWriter("https://crm.example/api", "token")
        with self.assertRaises(NotImplementedError):
            writer.write(None, None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main(verbosity=2)
