#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""daily_dispatch 纯逻辑单元测试：python -m unittest discover -s tests -v"""

from __future__ import annotations

import contextlib
import itertools
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from daily_dispatch import (  # noqa: E402
    ErrorKind, FailureInjector, HoldError, Ledger, PipelineError, RetryPolicy,
    RunContext, apply_filters, ascii_table, call_with_retry, eval_condition,
    render_template, transform_rows, validate_rows, write_standard, RunLogger,
    display_width,
)

# 临时目录放在工作区内，清理用 best-effort：
# 某些受限环境下系统 %TEMP% 的删除/改权限会被沙箱拒绝，不该因此判定测试失败
TMPROOT = Path(__file__).resolve().parent / "_tmp"
_counter = itertools.count()


@contextlib.contextmanager
def tmpdir():
    path = TMPROOT / f"case{next(_counter):03d}"
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)


class TestFilterEngine(unittest.TestCase):
    ROW = {"customer_name": "测试账号A", "status": "PAID", "amount": 12800.5, "phone": None}

    def test_leaf_operators(self):
        self.assertTrue(eval_condition(self.ROW, {"field": "status", "op": "eq", "value": "PAID"}))
        self.assertTrue(eval_condition(self.ROW, {"field": "amount", "op": "gte", "value": 100}))
        self.assertTrue(eval_condition(self.ROW, {"field": "status", "op": "in", "value": ["PAID"]}))
        self.assertTrue(eval_condition(self.ROW, {"field": "customer_name", "op": "regex",
                                                  "value": "(?i)(测试|test)"}))
        self.assertTrue(eval_condition(self.ROW, {"field": "phone", "op": "isnull"}))
        self.assertFalse(eval_condition(self.ROW, {"field": "amount", "op": "lt", "value": 100}))

    def test_composite_and_number_safety(self):
        cond = {"all": [{"field": "status", "op": "eq", "value": "PAID"},
                        {"any": [{"field": "amount", "op": "gt", "value": 1e9},
                                 {"field": "amount", "op": "gt", "value": 1}]}]}
        self.assertTrue(eval_condition(self.ROW, cond))
        # 非数字参与比较必须返回 False，而不是抛异常
        self.assertFalse(eval_condition(self.ROW, {"field": "customer_name", "op": "gt", "value": 1}))

    def test_unknown_operator_is_config_error(self):
        with self.assertRaises(PipelineError) as ctx:
            eval_condition(self.ROW, {"field": "amount", "op": "approximately", "value": 1})
        self.assertEqual(ctx.exception.kind, ErrorKind.CONFIG)

    def test_first_match_wins_and_stats(self):
        rows = [{"n": "a"}, {"n": "b"}, {"n": "c"}]
        rules = [
            {"id": "R1", "action": "drop", "when": {"field": "n", "op": "eq", "value": "a"}},
            {"id": "R2", "action": "keep", "when": {"field": "n", "op": "eq", "value": "b"}},
        ]
        kept, stats = apply_filters(rows, rules, default_action="drop")
        self.assertEqual([r["n"] for r in kept], ["b"])
        self.assertEqual(stats["R1"], 1)
        self.assertEqual(stats["R2"], 1)
        self.assertEqual(stats["__default__"], 1)


class TestTransform(unittest.TestCase):
    CFG = {"columns": [
        {"target": "订单号", "source": "order_id", "type": "str"},
        {"target": "金额", "source": "amount", "type": "float", "precision": 2},
        {"target": "日期", "source": "created_at", "type": "date", "format": "%Y-%m-%d"},
        {"target": "电话", "source": "phone", "type": "str", "mask": "phone",
         "required": False, "default": ""},
        {"target": "状态", "source": "status", "type": "enum",
         "mapping": {"PAID": "已支付", "default": "其他"}},
        {"target": "来源", "const": "订单系统"},
    ]}

    def test_normalization_and_mask(self):
        row = {"order_id": "SO-1", "amount": "12800.456", "created_at": "2026/11/27 09:12:33",
               "phone": "13812345678", "status": "PAID"}
        out, cols = transform_rows([row], self.CFG)
        self.assertEqual(out[0]["订单号"], "SO-1")
        self.assertEqual(out[0]["金额"], 12800.46)
        self.assertEqual(out[0]["日期"], "2026-11-27")
        self.assertEqual(out[0]["电话"], "138****5678")   # PII 脱敏
        self.assertEqual(out[0]["状态"], "已支付")
        self.assertEqual(out[0]["来源"], "订单系统")
        self.assertEqual(len(cols), 6)

    def test_enum_unknown_falls_back_to_default(self):
        row = {"order_id": "x", "amount": 1, "created_at": "2026-11-27", "status": "WEIRD"}
        out, _ = transform_rows([row], self.CFG)
        self.assertEqual(out[0]["状态"], "其他")

    def test_bad_value_is_data_error(self):
        with self.assertRaises(PipelineError) as ctx:
            transform_rows([{"order_id": "x", "amount": "abc", "created_at": "2026-11-27"}], self.CFG)
        self.assertEqual(ctx.exception.kind, ErrorKind.DATA)

    def test_write_standard_roundtrip(self):
        with tmpdir() as tmp:
            rows = [{"a": "中", "b": 1}]
            path = write_standard(rows, ["a", "b"], {"output_format": "csv"}, Path(tmp) / "out")
            self.assertTrue(path.exists() and path.suffix == ".csv")
            self.assertIn("中", path.read_text(encoding="utf-8-sig"))


class TestValidation(unittest.TestCase):
    CFG = {"min_rows": 1, "max_null_ratio": 0.05, "required_fields": ["id", "name"],
           "row_count_drift_ratio": 0.5, "history_window_days": 7}

    def test_empty_upstream_holds(self):
        with self.assertRaises(HoldError):
            validate_rows([], self.CFG, [])

    def test_missing_column_holds(self):
        with self.assertRaises(HoldError) as ctx:
            validate_rows([{"id": 1}], self.CFG, [])
        self.assertIn("缺少必需字段", str(ctx.exception))

    def test_null_ratio_holds(self):
        rows = [{"id": 1, "name": "a"}, {"id": 2, "name": ""}, {"id": 3, "name": ""}]
        with self.assertRaises(HoldError):
            validate_rows(rows, self.CFG, [])

    def test_row_count_drift_holds(self):
        rows = [{"id": i, "name": "x"} for i in range(10)]
        with self.assertRaises(HoldError) as ctx:
            validate_rows(rows, self.CFG, [1000, 1000, 1000])
        self.assertIn("偏差", str(ctx.exception))

    def test_happy_path_metrics(self):
        rows = [{"id": i, "name": "x"} for i in range(100)]
        metrics = validate_rows(rows, self.CFG, [95, 105])
        self.assertEqual(metrics["raw_count"], 100)
        self.assertLess(metrics["row_count_drift"], 0.5)


class TestRetry(unittest.TestCase):
    def test_transient_retries_then_succeeds(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise PipelineError(ErrorKind.TRANSIENT, "s", "boom")
            return "ok"

        log = RunLogger()
        result = call_with_retry(flaky, stage="s", policy=RetryPolicy(max_attempts=5), log=log,
                                 sleep=lambda _: None)
        self.assertEqual(result, "ok")
        self.assertEqual(calls["n"], 3)

    def test_permanent_never_retried(self):
        calls = {"n": 0}

        def bad():
            calls["n"] += 1
            raise PipelineError(ErrorKind.PERMANENT, "s", "401")

        with self.assertRaises(PipelineError):
            call_with_retry(bad, stage="s", policy=RetryPolicy(max_attempts=5),
                            log=RunLogger(), sleep=lambda _: None)
        self.assertEqual(calls["n"], 1)

    def test_exhaustion_raises_after_max_attempts(self):
        calls = {"n": 0}

        def always():
            calls["n"] += 1
            raise PipelineError(ErrorKind.TRANSIENT, "s", "timeout")

        with self.assertRaises(PipelineError):
            call_with_retry(always, stage="s", policy=RetryPolicy(max_attempts=3),
                            log=RunLogger(), sleep=lambda _: None)
        self.assertEqual(calls["n"], 3)

    def test_delay_is_capped_and_jittered(self):
        policy = RetryPolicy(base_delay=2, factor=10, max_delay=10, jitter=0.2)
        for attempt in range(1, 6):
            self.assertLessEqual(policy.delay_for(attempt), 12.0)


class TestTemplateAndTable(unittest.TestCase):
    def test_render_known_and_unknown(self):
        self.assertEqual(render_template("{{a}}-{{b}}", {"a": 1, "b": "x"}), "1-x")
        with self.assertRaises(PipelineError) as ctx:
            render_template("{{nope}}", {})
        self.assertEqual(ctx.exception.kind, ErrorKind.CONFIG)

    def test_braces_are_not_double_processed(self):
        self.assertEqual(render_template("literal {x} stays", {}), "literal {x} stays")

    def test_ascii_table_is_aligned(self):
        table = ascii_table([{"a": "中文列", "b": "1"}, {"a": "x", "b": "22"}], ["a", "b"], 5)
        lines = table.splitlines()
        # 按显示宽度对齐：中文占两列，各行列宽必须一致
        self.assertEqual(len({display_width(x) for x in lines}), 1)

    def test_ascii_table_truncates_long_input(self):
        rows = [{"a": str(i), "b": "x"} for i in range(30)]
        table = ascii_table(rows, ["a", "b"], 10)
        self.assertIn("仅预览前 10 行", table)
        self.assertEqual(len(table.splitlines()), 3 + 10 + 1 + 1)


class TestLedgerAndInjection(unittest.TestCase):
    def test_dry_run_entries_do_not_suppress_real_send(self):
        with tmpdir() as tmp:
            ledger = Ledger(Path(tmp) / "ledger.jsonl")
            ledger.append({"run_id": "r", "stage": "deliver", "status": "ok",
                           "content_hash": "abc", "dry_run": True})
            self.assertEqual(ledger.delivered_hashes("r"), set())
            ledger.append({"run_id": "r", "stage": "deliver", "status": "ok",
                           "content_hash": "abc", "dry_run": False})
            self.assertEqual(ledger.delivered_hashes("r"), {"abc"})

    def test_injector_respects_remaining_count(self):
        inj = FailureInjector("fetch:transient:2,deliver:permanent:1")
        for _ in range(2):
            with self.assertRaises(PipelineError) as ctx:
                inj.maybe_fail("fetch")
            self.assertEqual(ctx.exception.kind, ErrorKind.TRANSIENT)
        inj.maybe_fail("fetch")  # 次数用完，不再注入
        with self.assertRaises(PipelineError) as ctx:
            inj.maybe_fail("deliver")
        self.assertEqual(ctx.exception.kind, ErrorKind.PERMANENT)

    def test_manifest_is_json_serializable(self):
        with tmpdir() as tmp:
            ctx = RunContext(run_id="r", biz_date="2026-01-01", workdir=Path(tmp))
            json.dumps(ctx.manifest())  # Path 必须已被转成 str


if __name__ == "__main__":
    unittest.main(verbosity=2)
