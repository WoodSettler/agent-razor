"""运行报告。演示当天真正要被投到屏幕上的那一页。

原则：**先把"哪些地方是我替业务假设的"顶到最前面**，再讲数字。
否则业务负责人会默认整条链路都是已确认规则，会上做出的判断会建立在不存在的共识上。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from .config import SLOTS, Slot
from .models import (
    Assignment,
    Conflict,
    DecisionState,
    Lead,
    LeadCluster,
    ReviewItem,
    RunAssumption,
)


def _table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in row) + " |")
    return "\n".join(out)


def build_run_report(
    run_id: str,
    inputs: list[dict],
    counts: dict,
    assumptions: list[RunAssumption],
    notes: list[str],
    leads: list[Lead],
    clusters: list[LeadCluster],
    assignments: list[Assignment],
    conflicts: list[Conflict],
    reviews: list[ReviewItem],
    unroutable: list[tuple[LeadCluster, str]],
    command: str,
    outdir: str = "out",
) -> str:
    lines: list[str] = []
    lines.append(f"# 线索去重与分配 · 运行报告 `{run_id}`")
    lines.append("")
    lines.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 触发命令：`{command}`")
    lines.append(f"- 提示：**本报告是一次可重跑的运行结果，不是业务规则的定义**。"
                 "带 `assumed` 的行依赖下面列出的演示假设。")
    lines.append("")

    # ---- 假设必须最先出现 -------------------------------------------------
    lines.append("## 一、本次用到的演示假设（业务尚未拍板）")
    lines.append("")
    if assumptions:
        lines.append(_table(
            ["未定项", "本次取值", "为什么还没定", "不注入时的行为"],
            [[a.label, f"`{a.value}`", a.why_undecided, _undecided_behavior(a.key)]
             for a in assumptions],
        ))
    else:
        lines.append("本次没有注入任何假设：所有未定项都走了『挂起』路径，"
                     "产出的空白位置正是待业务拍板的点。")
    lines.append("")

    # ---- 结论 ------------------------------------------------------------
    lines.append("## 二、一句话结论")
    lines.append("")
    lines.append(
        f"读入 **{counts['raw_rows']}** 行原始线索 → 归并为 **{counts['clusters']}** 个客户线索"
        f"（合并掉 {counts['duplicates_removed']} 条重复）→ "
        f"其中 **{counts['assigned']}** 条已指定销售，"
        f"**{counts['pending']}** 条挂起（构成见下表，含地域无法映射与跨区撞单）；"
        f"另有 **{counts['reviews']}** 组进入人工确认队列（不占用上述条数，"
        "一组可能覆盖多条线索）。"
    )
    lines.append("")

    lines.append("## 三、计数与出口文件")
    lines.append("")
    lines.append(_table(
        ["环节", "数量", "出口文件", "说明"],
        [
            ["读入原始行", counts["raw_rows"], "—", "两个来源合计"],
            ["标准化后线索", counts["leads"], "—", "逐行保留来源行号"],
            ["去重后客户线索", counts["clusters"], f"`{outdir}/leads_deduped.csv`",
             f"强判重合并 {counts['merged_by_phone']} 簇 / 无手机号单条 {counts['no_basis_singles']} 条"
             f"（其中手机号与公司名皆无 {counts['no_key_singles']} 条）"],
            ["已分配（有销售）", counts["assigned"], f"`{outdir}/assignments.csv`", "可直接进 CRM"],
            ["挂起（等规则）", counts["pending"], f"`{outdir}/assignments.csv`",
             "『已分配 + 挂起 = 去重后客户线索数』，挂起里包含下面两行"],
            ["地域无法映射", counts["unroutable"], f"`{outdir}/unroutable.csv`", "需业务指定省份归属"],
            ["疑似重复待确认", counts["reviews"], f"`{outdir}/review_queue.csv`", "未自动合并"],
            ["跨区撞单", counts["conflicts"], f"`{outdir}/conflicts.csv`", "未自动仲裁"],
            ["审计日志", counts["clusters"], f"`{outdir}/audit_log.jsonl`", "append-only，可追到来源行"],
        ],
    ))
    lines.append("")

    # ---- 大区分布 --------------------------------------------------------
    lines.append("## 四、大区分布")
    lines.append("")
    per_region: Counter[str] = Counter()
    for a in assignments:
        if a.region:
            per_region[a.region.value] += 1
        elif a.state is DecisionState.NO_BASIS:
            per_region["（地域未映射）"] += 1
        else:
            per_region["（撞单挂起）"] += 1
    lines.append(_table(
        ["大区", "线索数"],
        [[region, str(n)] for region, n in sorted(per_region.items())],
    ))
    lines.append("")

    # ---- 未映射地域 ------------------------------------------------------
    if unroutable:
        lines.append("## 五、地域未映射明细（需要业务指定归属）")
        lines.append("")
        province_counter: Counter[str] = Counter()
        for _cluster, reason in unroutable:
            province_counter[reason] += 1
        lines.append(_table(
            ["原因", "线索数"],
            [[reason, str(n)] for reason, n in province_counter.most_common(10)],
        ))
        lines.append("")

    # ---- 数据质量 --------------------------------------------------------
    issues: Counter[str] = Counter()
    for lead in leads:
        for issue in lead.issues:
            issues[issue.split("：")[0]] += 1
    lines.append("## 六、数据质量 TOP 问题")
    lines.append("")
    if issues:
        lines.append(_table(
            ["问题", "条数"],
            [[issue, str(n)] for issue, n in issues.most_common(10)],
        ))
    else:
        lines.append("无。")
    lines.append("")

    # ---- 输入指纹 --------------------------------------------------------
    lines.append("## 七、输入指纹（用于核对演示用的到底是哪份文件）")
    lines.append("")
    lines.append(_table(
        ["来源", "文件", "编码", "表头行数", "数据行", "sha256(前16位)"],
        [[i["source"], i["path"], i["encoding"], str(len(i["headers"])),
          str(i["rows"]), i["sha256"][:16]] for i in inputs],
    ))
    lines.append("")

    if notes:
        lines.append("## 八、过程说明")
        lines.append("")
        for note in notes:
            lines.append(f"- {note}")
        lines.append("")

    if assumptions:
        lines.append("## 九、把假设换成业务结论要做什么")
        lines.append("")
        lines.append(_table(
            ["未定项", "候选项", "谁拍板", "拍板后要改的东西"],
            [[a.label, " / ".join(_options(a.key)), _owner(a.key), "只改配置，不改代码"]
             for a in assumptions],
        ))
        lines.append("")
    return "\n".join(lines)


def _slot(key: str) -> Slot | None:
    for slot in SLOTS:
        if slot.key == key:
            return slot
    return None


def _undecided_behavior(key: str) -> str:
    slot = _slot(key)
    return slot.undecided_behavior if slot else "未登记"


def _options(key: str) -> tuple[str, ...]:
    slot = _slot(key)
    return slot.options if slot else ()


def _owner(key: str) -> str:
    slot = _slot(key)
    return slot.owner if slot else "待指派"
