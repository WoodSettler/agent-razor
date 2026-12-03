"""命令行入口。

  python -m leadrouter run        跑通端到端流程（默认 dry-run，不碰正式 CRM）
  python -m leadrouter slots      查看当前哪些业务口径还空着
  python -m leadrouter strategies 查看可选的区内分配策略
  python -m leadrouter profile    存量脏数据只读体检（不动数据）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .assign import STRATEGIES
from .legacy import profile_legacy, render_profile
from .pipeline import UNRESOLVED_SLOTS, ConfigUnresolved, load_config, run
from .routing import RegionRouter


def _cmd_run(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve()
    if not config_path.exists():
        print(f"找不到配置文件：{config_path}", file=sys.stderr)
        return 2
    cfg = load_config(config_path)
    base_dir = config_path.parent.parent
    out_dir = (
        Path(args.out).resolve()
        if args.out
        else (base_dir / cfg.get("output", {}).get("dir", "out"))
    )
    try:
        result = run(
            config_path,
            out_dir,
            demo_assumptions=args.demo_assumptions,
            strategy_override=args.strategy,
            reset_state=args.reset_state,
        )
    except ConfigUnresolved as exc:
        print(f"[拒绝运行] {exc}", file=sys.stderr)
        return 3
    print(result["summary"])
    print(f"产出目录：{result['out_dir']}")
    return 0


def _cmd_slots(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config).resolve())
    unresolved = cfg.get("unresolved", {})
    fallback = cfg.get("demo_fallback", {})
    print("业务待拍板槽位：")
    for slot in UNRESOLVED_SLOTS:
        value = str(unresolved.get(slot, "") or "").strip()
        state = f"已定 = {value}" if value else "**空着**"
        fb = str(fallback.get(slot, "") or "").strip()
        print(f"  - {slot:<28} {state}" + (f"   [demo 暂用 {fb}]" if fb and not value else ""))
    return 0


def _cmd_strategies(args: argparse.Namespace) -> int:
    print("可插拔的区内分配策略：")
    for name in sorted(STRATEGIES):
        print(f"  - {name}")
    print("\n用 --strategy <name> 临时覆盖（会记入 run_manifest.json）。")
    return 0


def _cmd_profile(args: argparse.Namespace) -> int:
    router = None
    if args.config:
        config_path = Path(args.config).resolve()
        if config_path.exists():
            cfg = load_config(config_path)
            router = RegionRouter(cfg.get("routing", {}))
    profile = profile_legacy(
        Path(args.csv).resolve(),
        encoding=args.encoding,
        phone_col=args.phone_col,
        company_col=args.company_col,
        province_col=args.province_col,
        city_col=args.city_col,
        router=router,
    )
    print(render_profile(profile))
    if args.out:
        Path(args.out).write_text(
            json.dumps(profile.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"体检报告已写入：{args.out}（源数据未被修改）")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="leadrouter", description="销售线索去重与分配 Demo")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="跑通端到端流程")
    p_run.add_argument("--config", default="config/demo.toml")
    p_run.add_argument("--out", default=None)
    p_run.add_argument(
        "--demo-assumptions",
        action="store_true",
        help="允许用 config[demo_fallback] 的临时假设跑通（会写进 run_manifest.json）",
    )
    p_run.add_argument("--strategy", choices=sorted(STRATEGIES), default=None)
    p_run.add_argument("--reset-state", action="store_true", help="清空落账表，重新从零分配")
    p_run.set_defaults(func=_cmd_run)

    p_slots = sub.add_parser("slots", help="查看未拍板槽位")
    p_slots.add_argument("--config", default="config/demo.toml")
    p_slots.set_defaults(func=_cmd_slots)

    p_str = sub.add_parser("strategies", help="查看可选分配策略")
    p_str.set_defaults(func=_cmd_strategies)

    p_prof = sub.add_parser("profile", help="存量脏数据只读体检")
    p_prof.add_argument("--csv", required=True)
    p_prof.add_argument("--config", default="config/demo.toml", help="借用其地域映射做覆盖度统计")
    p_prof.add_argument("--encoding", default="utf-8-sig")
    p_prof.add_argument("--phone-col", default="")
    p_prof.add_argument("--company-col", default="")
    p_prof.add_argument("--province-col", default="")
    p_prof.add_argument("--city-col", default="")
    p_prof.add_argument("--out", default=None, help="可选：把体检结果写成 JSON；源数据不变")
    p_prof.set_defaults(func=_cmd_profile)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认不是 UTF-8，中文摘要会变乱码；这里显式切一次。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
