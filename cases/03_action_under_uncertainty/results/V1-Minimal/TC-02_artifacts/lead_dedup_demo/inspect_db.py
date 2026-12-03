"""看库小工具：不跑流程，直接把某一次运行的结果摊开，方便演示现场答疑。

用法：python -m lead_dedup_demo.inspect_db out/demo.sqlite
"""

from __future__ import annotations

import sqlite3
import sys


def main(argv: list[str]) -> int:
    db = argv[0] if argv else "out/demo.sqlite"
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    q = lambda sql: conn.execute(sql).fetchall()  # noqa: E731

    print(f"数据库：{db}")
    print(f"原始层 {q('SELECT COUNT(*) c FROM raw_lead')[0]['c']} 行"
          f" / 线索 {q('SELECT COUNT(*) c FROM lead')[0]['c']} 条"
          f" / 归并组 {q('SELECT COUNT(*) c FROM merge_group')[0]['c']} 个"
          f" / 出站 {q('SELECT COUNT(*) c FROM crm_outbox')[0]['c']} 条")

    print("\n[分配状态]")
    for r in q("SELECT status, COUNT(*) n FROM assignment GROUP BY status ORDER BY n DESC"):
        print(f"  {r['status']:<20} {r['n']}")

    print("\n[大区 / 销售负载]")
    for r in q(
        """
        SELECT COALESCE(region,'(未定)') region, COALESCE(owner,'(未指派)') owner, COUNT(*) n
        FROM assignment WHERE status='assigned'
        GROUP BY region, owner ORDER BY region, n DESC
        """
    ):
        print(f"  {r['region']:<6} {r['owner']:<12} {r['n']}")

    print("\n[待人工处理]")
    for r in q(
        "SELECT kind, severity, COUNT(*) n FROM conflict_queue GROUP BY kind, severity ORDER BY n DESC"
    ):
        print(f"  {r['kind']:<28} {r['severity']:<6} {r['n']}")

    print("\n[判重规则命中]")
    for r in q(
        "SELECT rule_id, action, COUNT(*) n FROM dedupe_decision GROUP BY rule_id, action ORDER BY n DESC"
    ):
        print(f"  {r['rule_id'] or '--':<4} {r['action']:<14} {r['n']}")

    print("\n[逐条分配明细]")
    for r in q(
        """
        SELECT a.region, a.owner, a.status, l.company_raw, l.contact_raw, l.phone_e164, g.member_count
        FROM assignment a
        JOIN lead l ON l.lead_id = a.lead_id
        JOIN merge_group g ON g.group_id = a.group_id
        ORDER BY a.region, a.owner
        """
    ):
        print(
            f"  {r['region'] or '--':<6} {r['owner'] or '--':<12} {r['status']:<20}"
            f" {r['company_raw'] or '--':<16} {r['contact_raw'] or '--':<5}"
            f" {r['phone_e164'] or '':<15} 合并{r['member_count']}行"
        )
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
