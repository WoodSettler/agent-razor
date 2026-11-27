#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
端到端场景验证器：把「每一步失败会怎样」变成可重复执行的断言。

    python verify.py

覆盖：正常分发 / 幂等抑制 / 瞬时故障重试耗尽 / 永久错误不重试 /
      数据质量 HOLD 与冻结与人工放行 / 投递失败断点续跑 /
      启动预检拦截 / dry-run 不污染幂等账本 / 单实例锁互斥
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from daily_dispatch import (  # noqa: E402
    EXIT_CONFIG, EXIT_DATA_HOLD, EXIT_OK, EXIT_PERMANENT, EXIT_TRANSIENT,
)

RUNS = ROOT / "runs"
STATE = ROOT / "state"
PIPELINE = "daily-business-dispatch"


def run(args: list[str], config: str = "config.toml") -> tuple[int, str]:
    proc = subprocess.run([sys.executable, str(ROOT / "daily_dispatch.py"),
                           "--config", config, *args],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def outbox(biz_date: str) -> Path:
    return RUNS / f"{PIPELINE}_{biz_date}" / "outbox"


def delivered(biz_date: str) -> bool:
    box = outbox(biz_date)
    return box.exists() and any(box.glob("*.eml"))


def hold_file(biz_date: str) -> Path:
    return STATE / "hold" / f"{PIPELINE}_{biz_date}.json"


class Case:
    def __init__(self, title: str, args: list[str], expect_exit: int,
                 config: str = "config.toml", expect_delivered: bool | None = None,
                 expect_hold: bool | None = None, expect_output: str | None = None,
                 setup=None, teardown=None):
        self.title = title
        self.args = args
        self.expect_exit = expect_exit
        self.config = config
        self.expect_delivered = expect_delivered
        self.expect_hold = expect_hold
        self.expect_output = expect_output
        self.setup = setup
        self.teardown = teardown


def make_bad_config() -> str:
    """模板变量写错，且故意带 UTF-8 BOM —— 两种常见配置事故一起验证。"""
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    text = text.replace("{{row_count}} 条", "{{rowcount}} 条")
    path = ROOT / "verify-bad-template.toml"
    path.write_text(text, encoding="utf-8-sig")
    return path.name


def lock_case_setup() -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / f".lock_{PIPELINE}").write_text('{"pid": 999999}', encoding="utf-8")


def lock_case_teardown() -> None:
    (RUNS / f".lock_{PIPELINE}").unlink(missing_ok=True)


def main() -> int:
    bad_config = make_bad_config()
    for path in (RUNS, STATE):
        shutil.rmtree(path, ignore_errors=True)

    cases = [
        Case("健康路径：采集->校验->初筛->转换->渲染->发送", ["--biz-date", "2026-12-01"],
             EXIT_OK, expect_delivered=True),
        Case("重复运行：幂等抑制，不二次打扰收件人", ["--biz-date", "2026-12-01"],
             EXIT_OK, expect_output="抑制重复投递"),
        Case("上游瞬时故障：指数退避重试 3 次后放弃", 
             ["--biz-date", "2026-12-02", "--simulate", "fetch:transient:9"],
             EXIT_TRANSIENT, expect_delivered=False),
        Case("上游永久错误(404/403)：不重试，直接失败",
             ["--biz-date", "2026-12-03", "--simulate", "fetch:permanent"],
             EXIT_PERMANENT, expect_delivered=False),
        Case("数据质量异常：HOLD，绝不发出坏数据",
             ["--biz-date", "2026-12-04", "--simulate", "validate:data"],
             EXIT_DATA_HOLD, expect_delivered=False, expect_hold=True),
        Case("HOLD 未确认时再次调度：冻结，拒绝执行",
             ["--biz-date", "2026-12-04"], EXIT_DATA_HOLD, expect_delivered=False),
        Case("人工确认后放行：继续完成分发",
             ["--biz-date", "2026-12-04", "--force-continue"], EXIT_OK,
             expect_delivered=True, expect_hold=False),
        Case("投递瞬时故障：SMTP 重试耗尽",
             ["--biz-date", "2026-12-05", "--simulate", "deliver:transient:9"],
             EXIT_TRANSIENT, expect_delivered=False),
        Case("断点续跑：从 deliver 阶段复用已渲染邮件重发",
             ["--biz-date", "2026-12-05", "--from-stage", "deliver"], EXIT_OK,
             expect_delivered=True),
        Case("转换期脏数据：同样 HOLD，不静默丢弃",
             ["--biz-date", "2026-12-06", "--simulate", "transform:data"],
             EXIT_DATA_HOLD, expect_delivered=False, expect_hold=True),
        Case("启动预检：模板变量写错 + 配置带 BOM，联网前即拦截",
             ["--biz-date", "2026-12-07"], EXIT_CONFIG, config=bad_config),
        Case("dry-run：只落盘，不写幂等账本", ["--biz-date", "2026-12-08", "--dry-run"],
             EXIT_OK, expect_delivered=True),
        Case("dry-run 之后的正式运行：必须真发，不被误判为重复",
             ["--biz-date", "2026-12-08"], EXIT_OK, expect_output="分发完成"),
        Case("单实例锁：已有实例运行时拒绝并发执行",
             ["--biz-date", "2026-12-09"], EXIT_PERMANENT,
             setup=lock_case_setup, teardown=lock_case_teardown),
    ]

    passed, failed = 0, []
    print("=" * 78)
    print("每日数据分发 Agent —— 端到端场景验证")
    print("=" * 78)
    for index, case in enumerate(cases, 1):
        if case.setup:
            case.setup()
        try:
            code, output = run(case.args, case.config)
        finally:
            if case.teardown:
                case.teardown()

        problems = []
        if code != case.expect_exit:
            problems.append(f"退出码 {code} != 期望 {case.expect_exit}")
        biz_date = case.args[case.args.index("--biz-date") + 1]
        if case.expect_delivered is not None and delivered(biz_date) != case.expect_delivered:
            problems.append(f"投递产物存在性 != 期望 {case.expect_delivered}")
        if case.expect_hold is not None and hold_file(biz_date).exists() != case.expect_hold:
            problems.append(f"HOLD 标记存在性 != 期望 {case.expect_hold}")
        if case.expect_output and case.expect_output not in output:
            problems.append(f"输出中未出现 {case.expect_output!r}")

        status = "PASS" if not problems else "FAIL"
        if problems:
            failed.append((case, problems, output))
        else:
            passed += 1
        print(f"[{status}] {index:>2}. {case.title}")

    print("-" * 78)
    print(f"通过 {passed}/{len(cases)}")
    for case, problems, output in failed:
        print(f"\n### 失败：{case.title}")
        for problem in problems:
            print(f"  - {problem}")
        print("  --- 输出 ---")
        print("\n".join("  " + line for line in output.strip().splitlines()[-25:]))

    # 幂等账本里不允许出现 dry-run 记录（否则会抑制正式发送）
    ledger = STATE / "ledger.jsonl"
    if ledger.exists():
        records = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
        dry = [r for r in records if r.get("dry_run")]
        if dry:
            print(f"\n[FAIL] 幂等账本中出现了 {len(dry)} 条 dry-run 记录")
            failed.append((None, ["dry-run 污染账本"], ""))

    (ROOT / bad_config).unlink(missing_ok=True)   # 清掉本次生成的临时配置
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
