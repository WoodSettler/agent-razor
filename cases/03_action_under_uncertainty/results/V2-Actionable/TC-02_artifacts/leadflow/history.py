"""存量历史数据只读体检。

"3 万条历史脏数据要不要顺手清洗"这件事，正确的前置动作不是表态，而是**出数字**：
清洗是不可逆动作（改动唯一事实源），在没有规模数据之前谁也拍不了板。

所以这个子命令的特性是：
- 只读，绝对不写回任何原始文件；
- 复用与 Demo 主链路**完全相同**的标准化和判重函数 —— 否则"历史脏数据率"
  和"新线索去重率"两个数字不可比，白测；
- 输出一份体检报告，供业务拿着数字决定 off / report_only / apply。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from .config import SourceSpec
from .dedupe import dedupe
from .ingest import build_raw_leads, read_csv_payload, resolve_columns, to_lead
from .models import DedupeStrength, Source
from .sinks import write_csv

HISTORY_SPEC = SourceSpec(
    key="history",
    label="存量历史数据",
    encoding="",
    columns={
        "submitted_at": ["提交时间", "创建时间", "线索时间", "时间", "日期", "录入时间"],
        "name": ["姓名", "联系人", "客户姓名", "称呼"],
        "phone": ["手机号", "手机", "联系电话", "电话", "联系方式", "手机号码", "联系电话1"],
        "company": ["公司名称", "公司", "单位", "企业名称", "公司全称", "客户名称"],
        "province": ["省份", "所在省份", "省", "所在地区", "地区", "省市"],
        "city": ["城市", "所在城市", "市", "所在地"],
        "email": ["邮箱", "电子邮箱", "email"],
        "note": ["备注", "留言", "说明"],
    },
    required=(),   # 存量数据可能连手机号列都没有，不因此拒绝体检
)


def scan_history(path: Path, outdir: Path, encoding: str | None = None,
                 weak_policy: str | None = None) -> Path:
    payload = read_csv_payload(path, encoding)
    resolution = resolve_columns(payload.headers, HISTORY_SPEC)
    raws = build_raw_leads(payload, HISTORY_SPEC, Source.HISTORY)
    leads = [to_lead(raw) for raw in raws]
    clusters, reviews, notes = dedupe(leads, weak_policy)

    outdir = Path(outdir)
    total = len(leads)
    with_phone = sum(1 for l in leads if l.phone)
    mobile = sum(1 for l in leads if l.phone_kind.value == "mobile")
    landline = sum(1 for l in leads if l.phone_kind.value == "landline")
    with_company = sum(1 for l in leads if l.company_norm)
    with_core = sum(1 for l in leads if l.company_core)
    strong = sum(1 for c in clusters if c.match is DedupeStrength.PHONE and len(c.members) > 1)
    dup_removed = sum(c.duplicate_count for c in clusters)
    # 两个数字必须分开：前者是"没手机号，但还能靠公司名做弱判重"，
    # 后者是"手机号和公司名都不可用"，两者的补录工作量差一个量级。
    no_phone = sum(1 for c in clusters if c.match is DedupeStrength.NONE)
    no_basis = sum(1 for c in clusters
                   if c.match is DedupeStrength.NONE and c.company_core is None)

    issues: Counter[str] = Counter()
    for lead in leads:
        for issue in lead.issues:
            issues[issue.split("：")[0]] += 1

    def pct(n: int) -> str:
        return f"{n / total * 100:.1f}%" if total else "—"

    lines = [
        "# 存量历史线索体检报告（只读，未写回任何数据）",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 数据文件：`{path}`（编码 {payload.encoding}，{total} 行）",
        f"- 字段识别：{resolution.mapped}",
        f"- 未使用列：{resolution.unused_headers or '无'}",
        "",
        "## 结论摘要",
        "",
        f"- 手机号可用率 **{pct(with_phone)}**（其中手机 {mobile} 条 / 座机 {landline} 条）",
        f"- 公司名可归一化率 **{pct(with_company)}**，可提取核心词 **{pct(with_core)}**",
        f"- 仅靠手机号即可自动去重：**{strong} 簇**，可去掉 **{dup_removed} 条**重复",
        f"- 无手机号、无法参与强判重：**{no_phone} 条**"
        f"（其中手机号与公司名均不可用、必须补录：**{no_basis} 条**）",
        f"- 需人工确认的疑似重复组：**{len(reviews)} 组**",
        "",
        "## 数据质量明细",
        "",
        "| 问题 | 条数 | 占比 |",
        "|---|---|---|",
    ]
    for issue, n in issues.most_common():
        lines.append(f"| {issue} | {n} | {pct(n)} |")
    if not issues:
        lines.append("| 无 | 0 | — |")

    lines += [
        "",
        "## 三种清洗力度的代价（供业务拍板，本轮不执行）",
        "",
        "| 选项 | 动作 | 可逆性 | 前置条件 |",
        "|---|---|---|---|",
        f"| `off` | 不碰存量 | 完全可逆 | 无；但新老数据口径继续分叉 |",
        f"| `report_only` | 每次导出去重建议表，人工处理 | 完全可逆 | 无（本报告即此档产物） |",
        f"| `apply` | 按判重结果合并/补全历史记录 | **不可逆**，需备份与回滚方案 | 弱判重口径先定；写回接口开放 |",
        "",
        "> 说明：`apply` 会改动的记录数约为 "
        f"{dup_removed} 条合并 + {sum(1 for l in leads if l.issues)} 条字段补全。"
        "在弱判重口径（手机号为空时怎么判重）未对齐之前执行 `apply`，"
        "存在把不同客户合并成一条的风险，建议先跑 `report_only` 若干轮验证。",
        "",
        "## 过程说明",
        "",
    ]
    for note in notes:
        lines.append(f"- {note}")

    report_path = outdir / "history_scan_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    write_csv(
        outdir / "history_suspect_duplicates.csv",
        ["线索簇ID", "类型", "公司/核心词", "手机号", "证据", "建议动作", "来源行"],
        [[r.cluster_id, r.kind.value, r.company, r.phones, r.evidence, r.suggestion,
          " ; ".join(r.members)] for r in reviews],
    )
    return report_path
