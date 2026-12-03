"""命令行入口。

    python -m leadpipe slots        # 打印未决项槽位表（给业务看的清单）
    python -m leadpipe run --demo-assumptions
    python -m leadpipe selftest     # 复跑一致性自检
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import ConfigError, DecisionBook, UndecidedSlotError, set_slot_value
from .pipeline import RunOptions, run_pipeline
from .models import AssignmentStatus

DEFAULT_WORKSPACE = Path(__file__).resolve().parents[2]


def _cmd_slots(args: argparse.Namespace) -> int:
    book = DecisionBook.load(Path(args.decisions), allow_demo_assumptions=True)
    rows = book.snapshot()
    width = max((len(r["key"]) for r in rows), default=10)
    print(f"{'槽位'.ljust(width)}  {'状态':<14} {'生效值':<22} 责任人 / 待补")
    print("-" * (width + 70))
    for row in rows:
        state = "已拍板" if row["source"] == "policy" else (
            "演示假定" if row["source"] == "demo_assumption" else "未决策")
        effective = row["effective_value"] or f"（演示用：{row['demo_assumption']}）"
        print(f"{row['key'].ljust(width)}  {state:<14} {effective:<22} {row['owner']} / {row['blocks']}")
    undecided = [r for r in rows if not r["decided_value"]]
    print(f"\n未拍板 {len(undecided)} 项：")
    for row in undecided:
        print(f"  - {row['key']}：{row['question']}（{row['owner']}，期望 {row['due']}）")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    options = RunOptions(
        workspace=Path(args.workspace),
        config_path=Path(args.config),
        decisions_path=Path(args.decisions),
        allow_demo_assumptions=args.demo_assumptions,
        reset_state=args.reset_state,
        out_dir=Path(args.out) if args.out else None,
    )
    try:
        result = run_pipeline(options)
    except UndecidedSlotError as exc:
        print(f"[未决项拦截]\n{exc}", file=sys.stderr)
        return 2
    except NotImplementedError as exc:
        print(f"[尚未实现]\n{exc}", file=sys.stderr)
        return 3

    counts = result.counts
    print(f"run_id={result.run_id}  生成时间={result.generated_at}")
    print(f"线索 {counts['leads_in']} 条 → 去重后 {counts['clusters']} 个客户实体"
          f"（合并掉 {counts['duplicates_removed']} 条重复）")
    print(f"  自动合并簇 {counts['auto_merged']} / 待人工复核 {counts['needs_review']}"
          f" / 独立线索 {counts['singletons']}")
    print(f"  已分配 {counts.get('assigned', 0)}，跨区仲裁 {counts.get('cross_region_conflict', 0)}，"
          f"待复核未分配 {counts.get('pending_review', 0)}，地域缺失 {counts.get('no_region', 0)}")
    print(f"  大区分布：{counts.get('by_region', {})}")
    if result.assumptions_applied:
        print("本次使用了演示假定（非业务结论，演示后必须拍板）：")
        for item in result.assumptions_applied:
            print(f"  - {item['key']} = {item['assumed_value']}（责任人：{item['owner']}）")
    print(f"输出目录：{result.output_dir}")
    return 0


def _cmd_selftest(args: argparse.Namespace) -> int:
    """同一输入跑两遍：结果必须一致。Demo 前一天用来防"现场翻车"。"""
    base = dict(workspace=Path(args.workspace), config_path=Path(args.config),
                decisions_path=Path(args.decisions), allow_demo_assumptions=True)
    first = run_pipeline(RunOptions(**base, reset_state=True, out_dir=Path(args.out) / "pass1"))
    second = run_pipeline(RunOptions(**base, reset_state=True, out_dir=Path(args.out) / "pass2"))
    fingerprint = [
        (a.cluster_id, a.region.value if a.region else "", a.owner or "", a.status.value)
        for a in second.assignments
    ]
    fingerprint_first = [
        (a.cluster_id, a.region.value if a.region else "", a.owner or "", a.status.value)
        for a in first.assignments
    ]
    problems: list[str] = []
    if fingerprint != fingerprint_first:
        problems.append("两次运行的分配结果不一致（轮询/负载状态或排序不稳定）")
    if second.run_id != first.run_id:
        problems.append(f"run_id 不稳定: {first.run_id} != {second.run_id}")
    if not second.assignments:
        problems.append("没有任何分配结果产出")
    assigned = [a for a in second.assignments if a.status is AssignmentStatus.ASSIGNED]
    if not assigned:
        problems.append("没有一条线索被成功分配，检查 [reps] 与 [region_membership] 配置")
    print(json.dumps(second.counts, ensure_ascii=False, indent=2))
    if problems:
        print("自检失败：")
        for item in problems:
            print(f"  - {item}")
        return 1
    print(f"自检通过：两次运行结果一致（{len(fingerprint)} 条分配记录）")
    return 0


def _cmd_decide(args: argparse.Namespace) -> int:
    """把业务结论写进 decisions.toml（现场切换用，避免手改 TOML）。"""
    path = Path(args.decisions)
    value = "" if (args.clear or args.value is None) else args.value
    book = DecisionBook.load(path, allow_demo_assumptions=False)
    slot = book.slots.get(args.key)
    if slot is None:
        print(f"没有槽位 {args.key}；可用槽位：{', '.join(book.slots)}", file=sys.stderr)
        return 2
    try:
        set_slot_value(path, args.key, value, slot.allowed)
    except ConfigError as exc:
        print(f"[配置错误] {exc}", file=sys.stderr)
        return 2
    if value:
        print(f"已写入结论：{args.key} = {value}（责任人 {slot.owner}）")
    else:
        print(f"已清空结论：{args.key} 回到「未决策」，演示将使用假定 {slot.demo_assumption!r}")
    remaining = [s.key for s in book.slots.values() if s.required and not s.decided and s.key != args.key]
    if value and remaining:
        print(f"其余 {len(remaining)} 项仍未有结论，重跑请继续带 --demo-assumptions：{', '.join(remaining)}")
    print("下一步：python -m leadpipe run" + (" --demo-assumptions" if not value or remaining else ""))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="leadpipe", description="销售线索自动去重与分配（Demo 骨架）")
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE), help="工作区根目录")
    parser.add_argument("--config", default="config/pipeline.toml")
    parser.add_argument("--decisions", default="config/decisions.toml")
    sub = parser.add_subparsers(dest="command", required=True)

    p_slots = sub.add_parser("slots", help="打印决项槽位表")
    p_slots.set_defaults(func=_cmd_slots)

    p_run = sub.add_parser("run", help="跑一遍完整链路")
    p_run.add_argument("--demo-assumptions", action="store_true",
                       help="允许使用 decisions.toml 里登记的演示假定（结果会逐条标注）")
    p_run.add_argument("--reset-state", action="store_true", help="清空轮询游标/负载状态，保证复现")
    p_run.add_argument("--out", default=None, help="输出目录，默认取 pipeline.toml 的 [sink].output_dir")
    p_run.set_defaults(func=_cmd_run)

    p_test = sub.add_parser("selftest", help="复跑一致性自检")
    p_test.add_argument("--out", default="out/selftest")
    p_test.set_defaults(func=_cmd_selftest)

    p_decide = sub.add_parser("decide", help="把业务结论写入 decisions.toml（现场切换）")
    p_decide.add_argument("key", help="槽位名，如 intra_region_assignment")
    p_decide.add_argument("value", nargs="?", default=None, help="取值；省略或配 --clear 表示清空结论")
    p_decide.add_argument("--clear", action="store_true", help="清空该槽位的结论，回到未决策")
    p_decide.set_defaults(func=_cmd_decide)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
