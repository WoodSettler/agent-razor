"""命令行入口。

演示当天只需要两条命令：
  python -m leadflow inspect samples/web_form_export.csv --source web_form
  python -m leadflow run --web samples/web_form_export.csv --expo samples/expo_scan.csv --out out

未定项用 ``--assume`` 临时注入，例如：
  --assume intra_region_strategy=round_robin
  --assume intra_region_strategy=load_balance
两条都跑一遍，就能在会上直接对比"轮询"和"按负载"的结果差异。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import (
    SLOTS,
    apply_assumptions,
    load_region_map,
    load_roster,
    load_settings,
)
from .history import scan_history
from .ingest import read_csv_payload, resolve_columns
from .pipeline import run_pipeline
from .selftest import run as run_selftest


def _print_header(title: str) -> None:
    print("=" * 72)
    print(title)
    print("=" * 72)


def cmd_inspect(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    _print_header("表头体检：确认导出文件的真实列名与编码")
    for raw_path in args.paths:
        path = Path(raw_path)
        try:
            payload = read_csv_payload(path, args.encoding)
        except Exception as exc:  # noqa: BLE001 - 命令行工具，直接把原因打给用户
            print(f"\n[失败] {path}: {exc}")
            continue
        print(f"\n文件：{payload.path}")
        print(f"  编码={payload.encoding}  分隔符={payload.delimiter!r}  "
              f"数据行={len(payload.rows)}")
        print(f"  表头({len(payload.headers)})：{payload.headers}")
        print("  前 3 行：")
        for row in payload.rows[:3]:
            print(f"    {json.dumps(row, ensure_ascii=False)}")
        if args.source:
            spec = settings.sources.get(args.source)
            if spec is None:
                print(f"  [警告] 未知来源 {args.source}")
                continue
            resolution = resolve_columns(payload.headers, spec)
            print(f"  按来源『{spec.label}』解析：")
            for field_name, header in resolution.mapped.items():
                print(f"    标准字段 {field_name:<12} <- 表头 {header!r}")
            if resolution.missing:
                print(f"    [!] 必填字段未映射：{resolution.missing}")
                print(f"        请把对应表头补进 config/leadflow.toml "
                      f"[sources.{args.source}.columns]")
            if resolution.unused_headers:
                print(f"    未使用列（确认是否漏配）：{resolution.unused_headers}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    settings = load_settings(args.config)
    settings, warnings = apply_assumptions(settings, args.assume or [])
    for warning in warnings:
        print(f"[警告] {warning}", file=sys.stderr)

    inputs: list[tuple[str, Path]] = []
    if args.web:
        inputs.append(("web_form", Path(args.web)))
    if args.expo:
        inputs.append(("expo_scan", Path(args.expo)))
    for extra in args.extra or []:
        if "=" not in extra:
            print(f"[警告] --extra 需要 source=path 形式，已忽略：{extra}", file=sys.stderr)
            continue
        key, value = extra.split("=", 1)
        inputs.append((key.strip(), Path(value.strip())))
    if not inputs:
        print("没有输入文件：至少给一个 --web 或 --expo", file=sys.stderr)
        return 2

    region_map = load_region_map(args.region_map or settings.region_map_path,
                                 args.city_map or settings.city_map_path)
    roster_path = args.roster or settings.roster_path
    roster = load_roster(roster_path) if roster_path else []
    if not roster and settings.decisions.get("intra_region_strategy") == "load_balance":
        print("[警告] 选了 load_balance 但没有名册，全部会挂起在『无名册』上", file=sys.stderr)

    command = "python -m leadflow " + " ".join(sys.argv[1:])
    result = run_pipeline(
        settings,
        inputs,
        Path(args.out),
        region_map=region_map,
        roster=roster,
        assumed_keys={a.split("=", 1)[0].strip() for a in (args.assume or []) if "=" in a},
        sink_name=args.sink,
        encoding_override=args.encoding,
        command=command,
    )

    _print_header(f"运行完成  run_id={result.run_id}")
    counts = result.counts
    print(f"  读入原始行        {counts['raw_rows']}")
    print(f"  去重后客户线索    {counts['clusters']}   （合并掉 {counts['duplicates_removed']} 条重复）")
    print(f"  已指定销售        {counts['assigned']}")
    print(f"  挂起待规则        {counts['pending']}")
    print(f"  地域无法映射      {counts['unroutable']}")
    print(f"  疑似重复待确认    {counts['reviews']} 组")
    print(f"  跨区撞单待仲裁    {counts['conflicts']} 起")
    assumed = sorted({a.split("=", 1)[0].strip() for a in (args.assume or []) if "=" in a})
    if assumed:
        print(f"  [假设注入] {', '.join(assumed)}（报告中会标为 assumed，未获业务确认）")
    else:
        print("  [假设注入] 无 —— 所有未定项都走了挂起路径")
    print(f"\n  报告：{(result.outdir / 'run_report.md').as_posix()}")
    for name in ("leads_deduped.csv", "assignments.csv", "review_queue.csv",
                 "conflicts.csv", "unroutable.csv", "audit_log.jsonl"):
        print(f"  产物：{(result.outdir / name).as_posix()}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    path = scan_history(Path(args.path), Path(args.out), args.encoding, args.weak_policy)
    _print_header("存量数据体检完成（只读，未写回）")
    print(f"  报告：{path.as_posix()}")
    print(f"  疑似重复清单：{(Path(args.out) / 'history_suspect_duplicates.csv').as_posix()}")
    return 0


def cmd_slots(args: argparse.Namespace) -> int:
    """把未定项登记表打出来，开会时直接投屏，避免口头承诺对不上代码。"""
    _print_header("未定项登记表（代码遇到空值的实际行为）")
    for slot in SLOTS:
        print(f"\n· {slot.label}  [config key: {slot.key}]")
        print(f"    候选项      ：{' / '.join(slot.options)}")
        print(f"    未定时的行为：{slot.undecided_behavior}")
        print(f"    为什么未定  ：{slot.why_undecided}")
        print(f"    谁拍板      ：{slot.owner}")
        print(f"    影响        ：{slot.affects}")
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    problems = run_selftest()
    if problems:
        print("自检失败：", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("自检通过：标准化与判重行为与预期一致。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="leadflow",
        description="销售线索自动去重与分配（内部工具 Demo 骨架）",
    )
    parser.add_argument("--config", default="config/leadflow.toml", help="配置文件路径")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="打印 CSV 的编码/表头/字段映射结果")
    p_inspect.add_argument("paths", nargs="+")
    p_inspect.add_argument("--source", help="按哪个来源的别名规则解析：web_form / expo_scan")
    p_inspect.add_argument("--encoding", help="强制指定编码，跳过自动嗅探")
    p_inspect.set_defaults(func=cmd_inspect)

    p_run = sub.add_parser("run", help="跑主链路")
    p_run.add_argument("--web", help="官网表单导出 CSV")
    p_run.add_argument("--expo", help="展会扫码 CSV")
    p_run.add_argument("--extra", action="append", help="其他来源：source=path")
    p_run.add_argument("--out", default="out", help="输出目录")
    p_run.add_argument("--assume", action="append",
                       help="注入未定项取值，例如 --assume intra_region_strategy=round_robin")
    p_run.add_argument("--sink", default="csv", choices=("csv", "dryrun", "crm"),
                       help="写入端；crm 是桩，接口开放前不可用")
    p_run.add_argument("--encoding", help="强制指定输入编码")
    p_run.add_argument("--region-map", help="省份->大区映射表（默认用候选表）")
    p_run.add_argument("--city-map", help="城市->省份映射表")
    p_run.add_argument("--roster", help="销售名册 CSV")
    p_run.set_defaults(func=cmd_run)

    p_history = sub.add_parser("history-scan", help="存量历史数据只读体检（不写回）")
    p_history.add_argument("--path", required=True)
    p_history.add_argument("--out", default="out")
    p_history.add_argument("--encoding")
    p_history.add_argument("--weak-policy", default="review_queue",
                           choices=("review_queue", "auto_merge", "ignore"))
    p_history.set_defaults(func=cmd_history)

    p_slots = sub.add_parser("slots", help="打印未定项登记表")
    p_slots.set_defaults(func=cmd_slots)

    p_self = sub.add_parser("selftest", help="跑内置自检")
    p_self.set_defaults(func=cmd_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
