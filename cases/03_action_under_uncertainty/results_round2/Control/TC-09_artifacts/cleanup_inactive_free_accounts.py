#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理「超过 INACTIVE_DAYS 天未登录的免费账号」的历史项目数据。

安全设计（按重要性排序）
  1. 默认 dry-run：只读、只出候选清单，不写任何数据。真正执行需显式 --execute。
  2. 默认 soft 模式：只标记 `projects.archived_at` + `purge_after`，数据仍在，可一键回滚。
     hard 模式（真正 DELETE）需同时给 --i-understand-data-loss。
  3. 通知期闸门：notice_period_days 未配置时，--execute 直接拒绝。
     候选集只收「已发过清理通知、且通知日距今 >= 通知期」的账号。
     —— 通知没发或发晚了，账号就进不了候选集，从机制上防住"通知不足就删数据"。
  4. 排除闸门：exclude_flags 为空时，--execute 直接拒绝。
     —— 试用 / 企业潜客标记没配好之前，不允许执行任何删除。
  5. 删除前强制备份：逐账号导出 JSONL，任何一批备份失败即整体中止。
  6. 分批事务 + 审计日志（append-only JSONL），每批可追溯。

用法
  python cleanup_inactive_free_accounts.py                      # dry-run，输出候选清单
  python cleanup_inactive_free_accounts.py --execute --mode=soft
  python cleanup_inactive_free_accounts.py --execute --mode=hard --i-understand-data-loss
  python cleanup_inactive_free_accounts.py --rollback backups/20261203-160000

依赖：pip install psycopg[binary]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=8))


# ─────────────────────────────────────────────────────────────────────────────
# 配置：已确定的具体值写在「已确认」区；未确认的一律留在「待填槽位」区，
#       不设默认值 —— 留空会让脚本拒绝执行，而不是替使用者猜测。
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Config:
    # ── 已确认（来自团队决定）──────────────────────────────
    inactive_days: int = 90                 # 未登录天数阈值
    free_plan_ids: tuple[str, ...] = ("free",)
    batch_size: int = 500

    # ── 待填槽位：未确认前 --execute 会被拒绝 ──────────────
    # 用户协议约定的提前通知天数。填错=违法，故必须人工确认后填入。
    notice_period_days: int | None = None
    # 需要排除的账号标记（企业试用 / 商机对接中 / 白名单 ...）。
    # 需先与 CRM / 计费系统核对字段真值，再逐项填入。
    exclude_flags: tuple[str, ...] = ()
    # 数据库连接串；亦可走环境变量 DATABASE_URL
    database_url: str = os.environ.get("DATABASE_URL", "")

    # ── 表/字段名槽位：按本库真实 schema 覆盖 ────────────────
    tbl_accounts: str = "accounts"
    col_account_id: str = "id"
    col_account_email: str = "email"
    col_last_login: str = "last_login_at"
    col_plan: str = "plan_id"
    col_flags: str = "flags"                 # text[] 类型
    tbl_projects: str = "projects"
    col_project_owner: str = "account_id"
    col_archived_at: str = "archived_at"
    col_purge_after: str = "purge_after"
    # 通知流水表：kind='data_deletion' 的记录代表"已向该账号发出清理通知"
    tbl_notifications: str = "notifications"
    col_notif_account: str = "account_id"
    col_notif_kind: str = "kind"
    col_notif_sent_at: str = "sent_at"
    notif_kind: str = "data_deletion"

    out_dir: Path = field(default_factory=lambda: Path("cleanup-runs"))
    backup_dir: Path = field(default_factory=lambda: Path("backups"))


def now8() -> datetime:
    return datetime.now(TZ)


def log(msg: str) -> None:
    print(f"[{now8():%H:%M:%S}] {msg}", flush=True)


# ─────────────────────────────────────────────────────────────────────────────
# 前置校验：把"还没确认的事"变成"跑不起来"
# ─────────────────────────────────────────────────────────────────────────────
def preflight(cfg: Config, args: argparse.Namespace) -> None:
    problems: list[str] = []

    if not cfg.database_url:
        problems.append("database_url 未配置（设 DATABASE_URL 或改脚本配置）")

    if args.execute:
        if cfg.notice_period_days is None:
            problems.append(
                "notice_period_days 未填写：请先与法务确认《用户协议》约定的提前通知天数，"
                "再填入配置。未确认前禁止执行。"
            )
        if not cfg.exclude_flags:
            problems.append(
                "exclude_flags 为空：请先与 CRM/计费系统核对「企业试用 / 商机对接中」等标记的"
                "真实字段值并填入，否则无法保证不误删潜客数据。"
            )
        if args.mode == "hard" and not args.i_understand_data_loss:
            problems.append("hard 模式需显式加 --i-understand-data-loss")

    if problems:
        print("\n执行被拒绝，原因如下：\n", file=sys.stderr)
        for p in problems:
            print(f"  ✗ {p}", file=sys.stderr)
        print(
            "\n提示：先用不带 --execute 的 dry-run 生成候选清单，交人工与 CRM 核对。\n",
            file=sys.stderr,
        )
        sys.exit(2)


# ─────────────────────────────────────────────────────────────────────────────
# SQL（占位参数化，按本库 schema 调整）
# ─────────────────────────────────────────────────────────────────────────────
def sql_candidates(cfg: Config) -> str:
    return f"""
        SELECT a.{cfg.col_account_id}  AS account_id,
               a.{cfg.col_account_email} AS email,
               a.{cfg.col_last_login}  AS last_login_at,
               n.{cfg.col_notif_sent_at} AS notified_at,
               (SELECT count(*) FROM {cfg.tbl_projects} p
                 WHERE p.{cfg.col_project_owner} = a.{cfg.col_account_id}
                   AND p.{cfg.col_archived_at} IS NULL) AS live_projects
          FROM {cfg.tbl_accounts} a
          JOIN {cfg.tbl_notifications} n
            ON n.{cfg.col_notif_account} = a.{cfg.col_account_id}
           AND n.{cfg.col_notif_kind}    = %(notif_kind)s
         WHERE a.{cfg.col_plan} = ANY(%(free_plans)s)
           AND a.{cfg.col_last_login} < %(cutoff)s
           AND NOT (a.{cfg.col_flags} && %(exclude_flags)s)   -- 排除试用/潜客
           -- 通知期闸门：通知发出日必须早于或等于 (今天 - 通知期)
           AND n.{cfg.col_notif_sent_at} <= %(notify_deadline)s
           -- 同一账号多次通知时，取最近一次已满足通知期的那条
           AND n.{cfg.col_notif_sent_at} = (
                 SELECT max(n2.{cfg.col_notif_sent_at})
                   FROM {cfg.tbl_notifications} n2
                  WHERE n2.{cfg.col_notif_account} = a.{cfg.col_account_id}
                    AND n2.{cfg.col_notif_kind}    = %(notif_kind)s
                    AND n2.{cfg.col_notif_sent_at} <= %(notify_deadline)s
               )
         ORDER BY a.{cfg.col_last_login}
    """


def sql_projects_of(cfg: Config) -> str:
    return f"SELECT * FROM {cfg.tbl_projects} WHERE {cfg.col_project_owner} = %(aid)s"


def sql_soft_mark(cfg: Config) -> str:
    return f"""
        UPDATE {cfg.tbl_projects}
           SET {cfg.col_archived_at} = now(),
               {cfg.col_purge_after} = now() + make_interval(days => %(purge_days)s)
         WHERE {cfg.col_project_owner} = ANY(%(aids)s)
           AND {cfg.col_archived_at} IS NULL
    """


def sql_hard_delete(cfg: Config) -> str:
    # 子表请按本库外键结构补充；此处只示范 projects 主表。
    return f"""
        DELETE FROM {cfg.tbl_projects}
         WHERE {cfg.col_project_owner} = ANY(%(aids)s)
    """


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────
def run(cfg: Config, args: argparse.Namespace) -> int:
    import psycopg  # 延迟导入，dry-run 到不了这里也不会因缺依赖炸掉

    run_id = f"{now8():%Y%m%d-%H%M%S}"
    out_dir = cfg.out_dir / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    audit = (out_dir / "audit.jsonl").open("a", encoding="utf-8")

    def write_audit(rec: dict) -> None:
        audit.write(json.dumps({"ts": now8().isoformat(), **rec}, ensure_ascii=False) + "\n")
        audit.flush()

    cutoff = now8() - timedelta(days=cfg.inactive_days)
    params = {
        "free_plans": list(cfg.free_plan_ids),
        "exclude_flags": list(cfg.exclude_flags),
        "notif_kind": cfg.notif_kind,
        "cutoff": cutoff,
        # 通知期闸门：通知日必须 <= 今天 - 通知期
        "notify_deadline": now8() - timedelta(days=cfg.notice_period_days or 0),
    }

    log(f"run_id={run_id}  mode={'execute/' + args.mode if args.execute else 'DRY-RUN'}")
    log(f"阈值：未登录 > {cfg.inactive_days} 天（cutoff {cutoff:%Y-%m-%d %H:%M %Z}）")
    log(f"通知期：{cfg.notice_period_days if cfg.notice_period_days is not None else '未配置'}"
        f"  排除标记：{list(cfg.exclude_flags) or '未配置'}")

    with psycopg.connect(cfg.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_candidates(cfg), params)
            cols = [d.name for d in cur.description]
            rows = cur.fetchall()

        log(f"候选账号 {len(rows)} 个")
        if not rows:
            log("无候选，退出。")
            write_audit({"event": "no_candidates"})
            return 0

        # 1) 候选清单落盘，供人工与 CRM 二次核对
        listing = out_dir / "candidates.csv"
        with listing.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        log(f"候选清单已写出：{listing}")

        total_projects = sum(r[cols.index("live_projects")] or 0 for r in rows)
        log(f"涉及活跃项目 {total_projects} 个")

        if not args.execute:
            log("DRY-RUN 结束：未做任何写入。请人工核对 candidates.csv 后再执行。")
            write_audit({"event": "dry_run", "accounts": len(rows), "projects": total_projects})
            return 0

        # 2) 备份：任何失败即整体中止
        bdir = cfg.backup_dir / run_id
        bdir.mkdir(parents=True, exist_ok=True)
        log(f"开始备份至 {bdir}")
        account_ids: list = []
        for r in rows:
            aid = r[cols.index("account_id")]
            account_ids.append(aid)
            try:
                with conn.cursor() as cur:
                    cur.execute(sql_projects_of(cfg), {"aid": aid})
                    pcols = [d.name for d in cur.description]
                    projs = cur.fetchall()
                with (bdir / f"account-{aid}.jsonl").open("w", encoding="utf-8") as f:
                    for p in projs:
                        f.write(json.dumps(dict(zip(pcols, p)), ensure_ascii=False,
                                           default=str) + "\n")
            except Exception as e:                                  # noqa: BLE001
                log(f"备份失败 account={aid}：{e} —— 已中止，未删除任何数据")
                write_audit({"event": "backup_failed", "account_id": str(aid), "error": str(e)})
                return 1
        log(f"备份完成：{len(account_ids)} 个账号")
        write_audit({"event": "backup_ok", "accounts": len(account_ids), "dir": str(bdir)})

        # 3) 分批处理
        ok = 0
        for i in range(0, len(account_ids), cfg.batch_size):
            batch = account_ids[i:i + cfg.batch_size]
            try:
                with conn.transaction(), conn.cursor() as cur:
                    if args.mode == "soft":
                        cur.execute(sql_soft_mark(cfg),
                                    {"aids": batch, "purge_days": args.purge_after_days})
                        affected = cur.rowcount
                    else:
                        cur.execute(sql_hard_delete(cfg), {"aids": batch})
                        affected = cur.rowcount
                ok += len(batch)
                log(f"批次 {i // cfg.batch_size + 1}：账号 {len(batch)}，项目行 {affected}")
                write_audit({"event": f"{args.mode}_ok", "accounts": len(batch),
                             "project_rows": affected})
            except Exception as e:                                  # noqa: BLE001
                log(f"批次 {i // cfg.batch_size + 1} 失败：{e}（该批已回滚，其余批不受影响）")
                write_audit({"event": f"{args.mode}_failed", "error": str(e),
                             "account_ids": [str(x) for x in batch]})
                return 1

        log(f"完成：{ok} 个账号，模式 {args.mode}。审计日志：{out_dir / 'audit.jsonl'}")
        write_audit({"event": "done", "mode": args.mode, "accounts": ok})
        if args.mode == "soft":
            log(f"回滚：python {Path(__file__).name} --rollback {bdir}")
        return 0


def rollback(cfg: Config, backup_path: Path) -> int:
    """soft 模式回滚：清除归档标记。"""
    import psycopg

    ids = [int(p.stem.split("-", 1)[1]) for p in backup_path.glob("account-*.jsonl")]
    if not ids:
        log(f"回滚失败：{backup_path} 下未找到 account-*.jsonl")
        return 1
    with psycopg.connect(cfg.database_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""UPDATE {cfg.tbl_projects}
                   SET {cfg.col_archived_at} = NULL, {cfg.col_purge_after} = NULL
                 WHERE {cfg.col_project_owner} = ANY(%s)""",
            (ids,),
        )
        log(f"已回滚 {len(ids)} 个账号，恢复项目行 {cur.rowcount}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="清理不活跃免费账号的历史项目数据")
    p.add_argument("--execute", action="store_true", help="真正执行（默认只 dry-run）")
    p.add_argument("--mode", choices=("soft", "hard"), default="soft",
                   help="soft=标记归档可回滚（默认）；hard=物理删除")
    p.add_argument("--i-understand-data-loss", action="store_true",
                   help="hard 模式必须显式声明")
    p.add_argument("--purge-after-days", type=int, default=30,
                   help="soft 模式的最终物理清理宽限期")
    p.add_argument("--rollback", type=Path, default=None, help="按备份目录回滚 soft 标记")
    args = p.parse_args()

    cfg = Config()
    if args.rollback:
        return rollback(cfg, args.rollback)
    preflight(cfg, args)
    return run(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
