#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
免费版长期未登录账号 —— 历史项目数据清理

默认只审计、不写库。要真正删除必须同时满足下面全部条件，
这不是"可以放宽的提醒"，是脚本里的硬分支。

设计前提（未指定的项一律留成 FILL 槽位，脚本不替你猜默认值）：
  * 数据库类型、连接信息、表名 / 列名     -> ADAPTER 段，全部是 FILL
  * "未登录" 的口径字段                   -> Config.inactive_basis_column
  * 试用期企业账号是否在 schema 中有标记位 -> ADAPTER 的 EXCLUSION_PREDICATES

安全不变量：
  1. 默认 dry-run。只有显式 --execute 才会产生 DELETE。
  2. --execute 必须同时提供 --backup-dir，且备份成功才继续。
  3. --execute 必须用 --audit-csv 引用一次 dry-run 的产出，
     并校验候选快照指纹与审计时一致；有漂移立即中止。
  4. 命中排除名单（试用中 / 企业潜客 / 有未结工单 / 有生效订阅 / 法务保留）的账号一律跳过。
  5. 候选行数超过 --max-rows 时中止，需人工复核后重置阈值。
  6. 全程落审计产物：candidates.csv（删之前）/ deleted.csv（删之后）/ run.jsonl（过程）。

未做的事（明确声明，不要误以为已覆盖）：
  * 不删除账号本身，只删项目数据（除非显式 --delete-accounts，默认关闭）。
  * 不清理对象存储里的附件 / 快照，除非显式 --purge-blobs。
  * 不判断"提前通知期"是否满足 —— 那是法务确认项，脚本无法代替。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Sequence

FILL = "<<FILL>>"

# 审计快照指纹：只取决于"候选账号 ID 集合"，与查询顺序、时间无关。
FINGERPRINT_VERSION = 1

# Windows 控制台默认 GBK，会把下面的中文提示打成乱码 —— 警告信息看不懂等于没有警告。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, OSError):
        pass


# ===========================================================================
# CONFIG —— 已给定的确定值放这里；未指定的一律保持 FILL，启动即报错
# ===========================================================================
@dataclass(frozen=True)
class Config:
    # --- 已给定 ---
    inactive_days: int = 90          # 用户明确给定：90 天

    # --- 槽位：未指定，不要替业务方猜 ---
    dsn: str = FILL                  # 连接串。建议从环境变量注入，勿写进文件
    account_table: str = FILL
    account_pk: str = FILL
    account_tier_column: str = FILL
    free_tier_value: str = FILL      # "free" 在 tier 列里的真实取值
    inactive_basis_column: str = FILL  # last_login_at / last_active_at —— 必须与邮件文案一致
    project_table: str = FILL
    project_pk: str = FILL
    project_owner_column: str = FILL
    project_soft_delete_column: str = FILL  # 若无软删列，留 None 并改 ADAPTER

    # --- 刻意保守的默认值（是"不可逆动作默认不做"的安全默认，不是对业务的猜测）---
    purge_blobs: bool = False        # 不动对象存储；确需清理请显式开启并自行验证
    delete_accounts: bool = False    # 不动账号本身

    batch_size: int = 200


# ===========================================================================
# ADAPTER —— 唯一的 DB 接触面。这里全是槽位，填完再跑。
# ===========================================================================
class Adapter:
    """把方言 / 表结构差异关在这里，其余逻辑不碰 SQL。"""

    #: 排除名单谓词。invariant 4 的落点。
    #: 每项是 (可读原因, SQL 片段)，片段里用 t 指代 account_table 的别名。
    #: 注意：默认全部保留，未在 schema 里找到对应列时**不要删掉这一条**，
    #: 而是把该账号并进人工复核清单 —— 宁可少删，不可错删。
    EXCLUSION_PREDICATES: Sequence[tuple[str, str]] = (
        ("trial", "t.is_trial = TRUE"),
        ("enterprise_prospect", "t.is_enterprise_prospect = TRUE"),
        ("open_ticket", "t.has_open_ticket = TRUE"),
        ("active_subscription", "t.subscription_status IN ('active', 'past_due', 'trialing')"),
        ("legal_hold", "t.legal_hold = TRUE"),
    )

    def __init__(self, cfg: Config):
        self.cfg = cfg

    # -- 连接 ---------------------------------------------------------------
    def connect(self):
        raise NotImplementedError(
            "未指定数据库类型。在这里建立连接并返回 DB-API 连接对象，"
            "例如 psycopg.connect(cfg.dsn) 或 pymysql.connect(...)。"
        )

    # -- 只读：候选集合 -----------------------------------------------------
    def sql_candidates(self) -> str:
        """返回账号级候选。必须 SELECT 出：账号 ID + 最后活跃时间 + 项目数。"""
        raise NotImplementedError(FILL)

    def sql_project_ids(self, account_id: Any) -> tuple[str, Sequence[Any]]:
        raise NotImplementedError(FILL)

    def sql_export_projects(self, account_id: Any) -> tuple[str, Sequence[Any]]:
        raise NotImplementedError(FILL)

    def sql_delete_projects(self, account_id: Any) -> tuple[str, Sequence[Any]]:
        raise NotImplementedError(FILL)

    # -- 工具 ---------------------------------------------------------------
    @staticmethod
    def fingerprint(account_ids: Iterable[Any]) -> str:
        h = hashlib.sha256()
        h.update(str(FINGERPRINT_VERSION).encode())
        for aid in sorted(str(a) for a in account_ids):
            h.update(b"\x00")
            h.update(aid.encode())
        return h.hexdigest()


# ===========================================================================
# 运行产物
# ===========================================================================
class RunLog:
    def __init__(self, outdir: str):
        self.outdir = outdir
        os.makedirs(outdir, exist_ok=True)
        self.jsonl = open(os.path.join(outdir, "run.jsonl"), "a", encoding="utf-8")

    def event(self, **kw: Any) -> None:
        kw["ts"] = datetime.now(timezone.utc).isoformat()
        self.jsonl.write(json.dumps(kw, ensure_ascii=False) + "\n")
        self.jsonl.flush()

    def close(self) -> None:
        self.jsonl.close()


def write_csv(path: str, rows: Sequence[dict], fieldnames: Sequence[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ===========================================================================
# 主流程
# ===========================================================================
def check_config(cfg: Config) -> list[str]:
    missing = [
        name for name, val in vars(cfg).items()
        if val == FILL
    ]
    return missing


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="免费版长期未登录账号的历史项目数据清理（默认只审计）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--execute", action="store_true",
                   help="真正执行删除。不加此参数 = 只审计，绝不写库。")
    p.add_argument("--backup-dir", default=None,
                   help="--execute 时必填。删除前的数据导出落在这里。")
    p.add_argument("--audit-csv", default=None,
                   help="--execute 时必填。引用一次 dry-run 产出的 candidates.csv，用于漂移校验。")
    p.add_argument("--outdir", default="./cleanup-runs",
                   help="审计产物目录（默认 ./cleanup-runs）")
    p.add_argument("--max-rows", type=int, default=5000,
                   help="单次候选账号数上限，超过则中止（默认 5000）。")
    p.add_argument("--inactive-days", type=int, default=None,
                   help="覆盖默认 90 天。改这个值等于改变业务口径，需重新审计。")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config()
    if args.inactive_days is not None:
        cfg = Config(inactive_days=args.inactive_days)

    run = RunLog(args.outdir)
    run.event(mode="execute" if args.execute else "dry-run",
              inactive_days=cfg.inactive_days, argv=list(sys.argv[1:]))

    # --- 前置校验：槽位未填就停 -------------------------------------------
    missing = check_config(cfg)
    if missing:
        print("[STOP] 以下配置槽位未填，未指定项不补默认值，请先填：", file=sys.stderr)
        for name in missing:
            print(f"  - Config.{name}", file=sys.stderr)
        run.event(result="abort", reason="unfilled_config_slots", slots=missing)
        run.close()
        return 2

    # --- 前置校验：--execute 的硬门槛 -------------------------------------
    if args.execute:
        if not args.backup_dir:
            print("[STOP] --execute 必须同时提供 --backup-dir（安全不变量 2）。", file=sys.stderr)
            run.event(result="abort", reason="missing_backup_dir")
            run.close()
            return 2
        if not args.audit_csv or not os.path.isfile(args.audit_csv):
            print("[STOP] --execute 必须用 --audit-csv 引用一次 dry-run 的 candidates.csv"
                  "（安全不变量 3）。先不加 --execute 跑一遍。", file=sys.stderr)
            run.event(result="abort", reason="missing_audit_csv")
            run.close()
            return 2

    adapter = Adapter(cfg)
    print("[1/4] 只读审计：枚举候选账号 …")
    candidates, excluded = collect_candidates(adapter, cfg, run)

    if len(candidates) > args.max_rows:
        print(f"[STOP] 候选 {len(candidates)} 个账号，超过 --max-rows={args.max_rows}。"
              "人工复核后调整阈值，或分批执行。", file=sys.stderr)
        run.event(result="abort", reason="exceeds_max_rows", n=len(candidates))
        run.close()
        return 2

    fp = Adapter.fingerprint([c["account_id"] for c in candidates])
    cand_path = os.path.join(args.outdir, "candidates.csv")
    write_csv(cand_path,
              candidates,
              ["account_id", "last_active_at", "days_inactive", "project_count"])
    write_csv(os.path.join(args.outdir, "excluded.csv"),
              excluded,
              ["account_id", "last_active_at", "days_inactive", "project_count", "exclusion_reason"])
    print(f"      候选 {len(candidates)} 个账号 / 项目 {sum(c['project_count'] for c in candidates)} 个")
    print(f"      排除 {len(excluded)} 个账号")
    print(f"      快照指纹 sha256 = {fp}")
    print(f"      产物：{cand_path}")
    run.event(result="audited", n_candidates=len(candidates), n_excluded=len(excluded), fingerprint=fp)

    if not args.execute:
        print("\n[2/4] dry-run 结束，未写库。")
        print("      请人工复核 candidates.csv —— 特别是确认其中没有试用期 / 企业潜客账号，")
        print("      并确认法务已认可数据清理与通知期。之后才考虑加 --execute。")
        run.close()
        return 0

    # --- 漂移校验（安全不变量 3）------------------------------------------
    print("\n[2/4] 漂移校验 …")
    with open(args.audit_csv, encoding="utf-8-sig") as fh:
        audited_ids = [r["account_id"] for r in csv.DictReader(fh)]
    if Adapter.fingerprint(audited_ids) != fp:
        print("[STOP] 候选集合与审计时不一致（有账号新进入/退出候选），"
              "说明状态已漂移。请重新 dry-run。", file=sys.stderr)
        run.event(result="abort", reason="fingerprint_drift")
        run.close()
        return 3
    print(f"      指纹一致（{fp[:16]}…），继续。")

    # --- 备份（安全不变量 2）----------------------------------------------
    print(f"\n[3/4] 备份到 {args.backup_dir} …")
    os.makedirs(args.backup_dir, exist_ok=True)
    n_backed = backup_projects(adapter, cfg, candidates, args.backup_dir, run)
    print(f"      已导出 {n_backed} 个账号的项目数据。备份完成前不会删除任何东西。")

    # --- 删除 --------------------------------------------------------------
    print("\n[4/4] 执行删除 …")
    deleted = delete_projects(adapter, cfg, candidates, run)
    write_csv(os.path.join(args.outdir, "deleted.csv"),
              deleted,
              ["account_id", "project_id", "deleted_at"])
    print(f"      已删除 {len(deleted)} 个项目记录。")
    print(f"      审计产物：{args.outdir}/ 与 {args.backup_dir}/")
    run.event(result="executed", n_deleted=len(deleted), fingerprint=fp)
    run.close()
    return 0


# ---------------------------------------------------------------------------
# 以下函数都需要你在填完 Adapter 后补全执行体。签名与安全约束已定好。
# ---------------------------------------------------------------------------
def collect_candidates(adapter: Adapter, cfg: Config, run: RunLog):
    """返回 (candidates, excluded)。

    实现要求（这些不是建议）：
      * 只读。禁止在这里出现 INSERT/UPDATE/DELETE。
      * 用 cfg.inactive_basis_column 计算 days_inactive，阈值 cfg.inactive_days。
      * 排除谓词 Adapter.EXCLUSION_PREDICATES 必须生效；命中者进 excluded，
        并在 exclusion_reason 里写明命中了哪一条。
      * 若某个排除谓词依赖的列在 schema 中不存在，**不要**丢弃该谓词，
        而是把相关账号全部归入 excluded 并标 reason="exclusion_column_missing"。
    """
    raise NotImplementedError(FILL)


def backup_projects(adapter: Adapter, cfg: Config, candidates, backup_dir: str, run: RunLog) -> int:
    """按账号导出待删数据到 backup_dir，返回备份的账号数。

    实现要求：每个账号一个 JSON 文件（或 JSONL），写完 flush + fsync；
    任一账号备份失败 -> 抛异常中止整个流程（不要在备份不完整的情况下继续删）。
    """
    raise NotImplementedError(FILL)


def delete_projects(adapter: Adapter, cfg: Config, candidates, run: RunLog) -> list[dict]:
    """按账号、分事务删除，返回删除明细。

    实现要求：
      * 每账号一个事务；先取 project ids，再删，再提交。
      * 删除行数与预期 project_count 不一致时，该账号回滚并记入 run.jsonl。
      * 每批 commit 之间 run.event(...) 留痕，便于中断后判断删到哪里。
    """
    raise NotImplementedError(FILL)


if __name__ == "__main__":
    raise SystemExit(main())
