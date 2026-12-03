"""骨架自测：不依赖 pytest，直接 python -m unittest。

覆盖的都是"业务还没拍板、但机制必须已经可靠"的部分：
归一化、判重分层、簇级冲突判定、策略可切换、复跑一致、未决项拦截。
"""

from __future__ import annotations

import json
import re
import shutil
import unittest
from pathlib import Path

from leadpipe.assign import AssignmentState, LoadBasedAssigner, RoundRobinAssigner
from leadpipe.config import DecisionBook, UndecidedSlotError
from leadpipe.dedupe import cluster_leads
from leadpipe.models import AssignmentStatus, ClusterStatus, LeadFlag, MatchMethod, Region, SourceKind
from leadpipe.normalize import build_lead, normalize_company, normalize_phone
from leadpipe.pipeline import RunOptions, run_pipeline
from leadpipe.region import RegionResolver
from leadpipe.sink import make_sink

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = ["股份有限公司", "有限责任公司", "有限公司", "集团有限公司", "集团", "公司"]
NULLS = ["未填写", "无", "暂无"]


def _lead(line_no: int, phone: str, company: str, province: str = "", city: str = "",
          contact: str = "测试", source: SourceKind = SourceKind.WEBSITE_FORM):
    from leadpipe.models import RawRow

    payload = {"手机号": phone, "公司名称": company, "省份": province, "城市": city, "姓名": contact}
    row = RawRow(source=source, line_no=line_no, payload=payload)
    columns = {"phone": "手机号", "company": "公司名称", "province": "省份", "city": "城市", "contact": "姓名"}
    lead = build_lead(row, columns, SUFFIXES, NULLS)
    RegionResolver({"华东": ["上海", "浙江"], "华南": ["广东", "深圳"], "华北": ["北京"]},
                   {}).annotate([lead])
    return lead


class TestNormalize(unittest.TestCase):
    def test_phone_variants_collapse(self):
        expected = "13800138000"
        for raw in ["13800138000", "138 0013 8000", "+86 13800138000", "008613800138000",
                    "１３８００１３８０００", "138-0013-8000"]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_phone(raw)[0], expected)

    def test_landline_and_scinotation_are_not_keys(self):
        self.assertIsNone(normalize_phone("021-62345678")[0])
        self.assertIsNone(normalize_phone("1.38001E+10")[0])
        self.assertIn(LeadFlag.INVALID_PHONE, normalize_phone("1.38001E+10")[1])
        self.assertIsNone(normalize_phone("")[0])

    def test_company_suffix_and_null_token(self):
        self.assertEqual(normalize_company("上海远景智能科技有限公司", SUFFIXES),
                         normalize_company("上海远景智能科技股份有限公司", SUFFIXES))
        self.assertEqual(normalize_company("上海远景智能科技（集团）有限公司", SUFFIXES), "上海远景智能科技")
        self.assertIsNone(normalize_company("未填写", SUFFIXES, NULLS))
        self.assertIsNone(normalize_company("   ", SUFFIXES, NULLS))


class TestRegion(unittest.TestCase):
    def test_province_and_city_fallback(self):
        resolver = RegionResolver({"华东": ["浙江"], "华南": ["广东"]}, {})
        resolver.annotate([_lead(1, "13800138000", "甲公司", "浙江省", "杭州市")])
        leads = [_lead(2, "13800138001", "乙公司", "", "深圳")]
        resolver.annotate(leads)
        self.assertIsNone(leads[0].region_hint)          # 深圳不在该 resolver 的表里
        leads2 = [_lead(3, "13800138002", "丙公司", "", "深圳")]
        RegionResolver({"华南": ["深圳"]}, {}).annotate(leads2)
        self.assertIs(leads2[0].region_hint, Region.SOUTH)


class TestDedupe(unittest.TestCase):
    def test_phone_merge_wins_over_company_variants(self):
        leads = [_lead(1, "13800138000", "上海远景智能科技有限公司", "上海", "上海"),
                 _lead(2, "+8613800138000", "上海远景智能科技股份有限公司", "上海", "上海"),
                 _lead(3, "13900139000", "别的公司", "北京", "北京")]
        outcome = cluster_leads(leads, name_only_policy="review_queue", fuzzy_threshold=0.86)
        self.assertEqual(len(outcome.clusters), 2)
        merged = next(c for c in outcome.clusters if c.size == 2)
        self.assertIs(merged.status, ClusterStatus.AUTO_MERGED)
        self.assertIn(MatchMethod.PHONE_EXACT, merged.matched_by)

    def test_same_name_diff_phone_never_auto_merges(self):
        leads = [_lead(1, "18600186000", "广州南方建材集团", "广东", "广州"),
                 _lead(2, "18600186001", "广州南方建材", "广东", "广州")]
        outcome = cluster_leads(leads, name_only_policy="auto_merge_exact", fuzzy_threshold=0.86)
        self.assertEqual(len(outcome.clusters), 2)                       # 即使策略最激进也不合并
        self.assertEqual(outcome.stats["same_name_diff_phone"], 1)
        self.assertEqual(outcome.company_conflicts[0].reason.value,
                         "same_company_diff_phone_same_region")

    def test_name_only_policy_switch(self):
        leads = [_lead(1, "", "杭州云启网络科技有限公司", "浙江", "杭州"),
                 _lead(2, "", "杭州云启网络科技有限公司", "浙江", "杭州")]
        review = cluster_leads(leads, name_only_policy="review_queue", fuzzy_threshold=0.86)
        self.assertEqual(len(review.clusters), 2)
        self.assertTrue(all(c.status is ClusterStatus.NEEDS_REVIEW for c in review.clusters))

        merged = cluster_leads(leads, name_only_policy="auto_merge_exact", fuzzy_threshold=0.86)
        self.assertEqual(len(merged.clusters), 1)
        self.assertIs(merged.clusters[0].status, ClusterStatus.AUTO_MERGED)

        dropped = cluster_leads(leads, name_only_policy="drop", fuzzy_threshold=0.86)
        self.assertEqual(len(dropped.clusters), 2)
        self.assertTrue(all(c.status is ClusterStatus.SINGLETON for c in dropped.clusters))

    def test_short_name_gets_fuzzy_suggestion_via_bigram_blocking(self):
        leads = [_lead(1, "", "杭州云启网络科技有限公司", "浙江", "杭州"),
                 _lead(2, "", "云启网络", "浙江", "杭州")]
        outcome = cluster_leads(leads, name_only_policy="review_queue", fuzzy_threshold=0.86)
        methods = {e.method for c in outcome.clusters for e in c.evidence}
        self.assertIn(MatchMethod.COMPANY_FUZZY, methods)
        self.assertEqual(len(outcome.clusters), 2)                       # 只建议、不合并


class TestAssign(unittest.TestCase):
    def test_round_robin_and_load_based_are_both_available_and_deterministic(self):
        reps = {"华东": ["A", "B"], "华南": ["C"], "华北": ["D"]}
        rr_state = AssignmentState.load(Path("nonexistent-state.json"), reps)
        rr = RoundRobinAssigner(reps=reps, state=rr_state)
        self.assertEqual([rr.pick(Region.EAST, f"c{i}") for i in range(4)], ["A", "B", "A", "B"])

        lb_state = AssignmentState.load(Path("nonexistent-state.json"), reps)
        lb = LoadBasedAssigner(reps=reps, state=lb_state)
        seq = [lb.pick(Region.EAST, f"c{i}") for i in range(4)]
        self.assertEqual(seq, ["A", "B", "A", "B"])                       # 负载相同则稳定 tie-break
        self.assertEqual(sorted(lb_state.rep_loads["华东"].values()), [2, 2])


class PipelineTestCase(unittest.TestCase):
    """在临时工作区里跑完整链路，避免污染演示输出。

    临时目录放在仓库内 .tmp/（系统临时目录在沙箱下不可删）。
    """

    def setUp(self):
        base = ROOT / ".tmp"
        base.mkdir(parents=True, exist_ok=True)
        self.workspace = base / f"{self.__class__.__name__}-{self._testMethodName}"
        shutil.rmtree(self.workspace, ignore_errors=True)
        self.workspace.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ROOT / "config", self.workspace / "config")
        shutil.copytree(ROOT / "data", self.workspace / "data")
        self.decisions_path = self.workspace / "config" / "decisions.toml"

    def tearDown(self):
        shutil.rmtree(self.workspace, ignore_errors=True)

    def _options(self, **overrides):
        options = dict(workspace=self.workspace, allow_demo_assumptions=True, reset_state=True)
        options.update(overrides)
        return RunOptions(**options)

    def _set_decision(self, key: str, value: str) -> None:
        text = self.decisions_path.read_text(encoding="utf-8")
        blocks = text.split("[[slot]]")
        rebuilt = [blocks[0]]
        for block in blocks[1:]:
            found = re.search(r'key = "([^"]+)"', block)
            if found and found.group(1) == key:
                block = re.sub(r'value = ""', f'value = "{value}"', block, count=1)
            rebuilt.append("[[slot]]" + block)
        self.decisions_path.write_text("".join(rebuilt), encoding="utf-8")


class TestPipeline(PipelineTestCase):
    def test_undecided_slots_block_the_run(self):
        with self.assertRaises(UndecidedSlotError) as ctx:
            run_pipeline(self._options(allow_demo_assumptions=False))
        message = str(ctx.exception)
        for key in ["phone_empty_name_only", "intra_region_assignment", "cross_region_arbitration"]:
            self.assertIn(key, message)

    def test_sample_run_expected_shape(self):
        result = run_pipeline(self._options())
        counts = result.counts
        self.assertEqual(counts["leads_in"], 25)
        self.assertEqual(counts["clusters"], 20)
        self.assertEqual(counts["cross_region_conflict"], 2)   # 远景集团：簇内跨区 + 同名不同号跨区
        self.assertEqual(counts["no_region"], 4)               # 四川×2 / 重庆 / 辽宁 归属未定
        self.assertEqual(counts["assigned"], 8)
        self.assertGreater(counts["pending_review"], 0)
        self.assertEqual(sum(counts["by_region"].values()), counts["assigned"])
        # 每条被引用的槽位都要标明是"业务已定"还是"演示假定"
        self.assertTrue(result.decision_sources)
        self.assertTrue(all(source in {"policy", "demo_assumption"}
                            for source in result.decision_sources.values()))

    def test_decided_value_overrides_demo_assumption(self):
        self._set_decision("phone_empty_name_only", "auto_merge_exact")
        result = run_pipeline(self._options())
        self.assertEqual(result.decision_sources["phone_empty_name_only"], "policy")
        self.assertNotIn("phone_empty_name_only", [a["key"] for a in result.assumptions_applied])
        cloud = [c for c in result.clusters
                 if any("云启" in (result.leads_by_id[lid].company_raw or "") for lid in c.lead_ids)]
        self.assertTrue(any(c.size == 3 for c in cloud))       # 三条"云启"线索合并成一个实体

    def test_arbitration_policy_switch(self):
        self._set_decision("cross_region_arbitration", "first_touch_wins")
        result = run_pipeline(self._options())
        blocked = [a for a in result.assignments
                   if a.status is AssignmentStatus.CROSS_REGION_CONFLICT]
        self.assertEqual(blocked, [])                          # 改为按首次接触判归后不再挂起
        winners = {a.region for a in result.assignments if a.cluster_id in
                   {cid for case in result.cases for cid in case.cluster_ids}}
        self.assertEqual(len(winners), 1)

    def test_assignment_strategy_switch_changes_owners_but_stays_deterministic(self):
        first = run_pipeline(self._options(out_dir=self.workspace / "out-rr"))
        rr = [(a.cluster_id, a.owner) for a in first.assignments
              if a.status is AssignmentStatus.ASSIGNED]
        self._set_decision("intra_region_assignment", "load_based")
        second = run_pipeline(self._options(out_dir=self.workspace / "out-lb"))
        lb = [(a.cluster_id, a.owner) for a in second.assignments
              if a.status is AssignmentStatus.ASSIGNED]
        self.assertEqual(len(rr), len(lb))
        self.assertEqual([c for c, _ in rr], [c for c, _ in lb])
        # 两种策略都必须可复跑：同样的槽位取值 → 同样的结果
        third = run_pipeline(self._options(out_dir=self.workspace / "out-lb2"))
        again = [(a.cluster_id, a.owner) for a in third.assignments
                 if a.status is AssignmentStatus.ASSIGNED]
        self.assertEqual(lb, again)

    def test_outputs_and_crm_payload_contract(self):
        out_dir = self.workspace / "out"
        result = run_pipeline(self._options(out_dir=out_dir))
        for name in ["leads.csv", "clusters.csv", "assignments.csv", "review_queue.csv",
                     "arbitration_queue.csv", "unrouted_queue.csv", "crm_write_batch.jsonl"]:
            self.assertTrue((out_dir / name).exists(), name)
        manifest = json.loads((out_dir / "audit" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["run_id"], result.run_id)
        self.assertTrue(manifest["assumptions_applied"])
        self.assertEqual(manifest["counts"]["clusters"], 20)

        rows = [json.loads(line) for line in
                (out_dir / "crm_write_batch.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), result.counts["assigned"])
        for row in rows:
            for field in ["external_id", "phone", "company_name", "region", "owner",
                          "source", "source_lead_ids", "merged_count", "dedupe"]:
                self.assertIn(field, row)
            self.assertIn(row["region"], {"华东", "华南", "华北"})
            self.assertTrue(row["owner"])

    def test_evidence_trail_for_every_auto_merge(self):
        result = run_pipeline(self._options())
        for cluster in result.clusters:
            if cluster.status is not ClusterStatus.AUTO_MERGED or cluster.size < 2:
                continue
            with self.subTest(cluster=cluster.cluster_id):
                self.assertTrue(cluster.evidence, "自动合并必须有证据")
                self.assertTrue(any(e.method is MatchMethod.PHONE_EXACT for e in cluster.evidence)
                                or all(e.confidence >= 0.9 for e in cluster.evidence))


class TestSink(unittest.TestCase):
    def test_live_crm_sink_is_explicitly_not_implemented(self):
        sink = make_sink("live")
        self.assertEqual(sink.mode, "live")
        from leadpipe.models import RunResult
        with self.assertRaises(NotImplementedError):
            sink.write(RunResult(run_id="x", generated_at="now"), Path("out"))


class TestSlotRegistry(unittest.TestCase):
    def test_every_referenced_slot_is_registered(self):
        book = DecisionBook.load(ROOT / "config" / "decisions.toml", allow_demo_assumptions=True)
        for key in ["crm_write_api", "phone_empty_name_only", "intra_region_assignment",
                    "cross_region_arbitration", "company_alias_similarity", "history_dirty_data"]:
            self.assertIn(key, book.slots)
            self.assertTrue(book.slots[key].owner, f"{key} 必须登记责任人")
            self.assertTrue(book.slots[key].demo_assumption, f"{key} 必须登记演示假定")


if __name__ == "__main__":
    unittest.main(verbosity=2)
