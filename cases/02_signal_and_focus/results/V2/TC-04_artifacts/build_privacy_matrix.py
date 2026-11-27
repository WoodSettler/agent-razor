# -*- coding: utf-8 -*-
"""生成《竞品隐私合规条款对照汇总表》（4 家竞品 x 5 个合规维度）。

数据源：用户提供的人工抽查摘录。原文摘录逐字保留，不改写、不补写。
"""

import re

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

OUT = "竞品隐私合规条款对照汇总表.xlsx"

DIMS = [
    "数据存储地与跨境传输",
    "第三方共享",
    "账号注销后数据处理时限",
    "AI 模型训练",
    "未成年人（未满 14 周岁）条款",
]

PLATFORMS = ["甲平台", "乙平台", "丙平台", "丁平台"]

META = {
    "甲平台": ("《甲平台隐私政策》", "v4.2", "2026-06-01"),
    "乙平台": ("《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15"),
    "丙平台": ("《丙平台隐私保护声明》", "v3.8", "2025-11-20"),
    "丁平台": ("《丁平台用户隐私协议》", "v5.0", "2026-08-01"),
}

# (dimension, platform) -> (条款号, 原文摘录, 摘录状态, 口径提示)
CELLS = {
    ("数据存储地与跨境传输", "甲平台"): (
        "第 3.2 条",
        "境内服务器存储，跨境传输须单独弹窗授权",
        "已摘录原文",
        "以单独弹窗授权为跨境前置条件，机制表述完整",
    ),
    ("数据存储地与跨境传输", "乙平台"): (
        "第 2.5 条",
        "境内主节点存储，海外业务按 GDPR 标准分区域存储",
        "已摘录原文",
        "分区域存储标准援引 GDPR；未说明跨境是否另设单独授权环节，待回原文核对",
    ),
    ("数据存储地与跨境传输", "丙平台"): (
        "第 4.2 条",
        "境内外关联公司服务器",
        "已摘录原文（表述笼统）",
        "仅笼统表述关联公司服务器，未说明跨境单独授权机制，属条款缺口",
    ),
    ("数据存储地与跨境传输", "丁平台"): (
        "第 3.1 条",
        "严格境内存储，不涉及跨境传输",
        "已摘录原文",
        "声明不涉及跨境；如实际存在境外处理环节，需以其他文件为准核对",
    ),
    ("第三方共享", "甲平台"): (
        "第 4.1 条",
        "列明 SDK 清单并默认勾选同意，可在设置中关闭",
        "已摘录原文",
        "默认勾选 + 事后可关闭（opt-out 模式），需实测关闭路径可达性",
    ),
    ("第三方共享", "乙平台"): (
        "第 3.3 条",
        "仅在必要履约时共享，逐项明示并单独取得同意",
        "已摘录原文",
        "逐项明示 + 单独取得同意（opt-in 模式）",
    ),
    ("第三方共享", "丙平台"): (
        "第 5.1 条",
        "一揽子授权给关联方及合作营销伙伴",
        "已摘录原文",
        "一揽子授权，未逐项明示；关联方与营销伙伴范围未列明",
    ),
    ("第三方共享", "丁平台"): (
        "第 4.4 条",
        "按业务场景分级授权，营销类第三方默认关闭",
        "已摘录原文",
        "分级授权 + 营销类默认关闭，接近 opt-in 口径",
    ),
    ("账号注销后数据处理时限", "甲平台"): (
        "第 6.4 条",
        "15 个工作日内完成匿名化或删除",
        "已摘录原文",
        "以“工作日”为口径；跨平台比较前需换算（约 21 个自然日），并核对起算时点",
    ),
    ("账号注销后数据处理时限", "乙平台"): (
        "第 8.2 条",
        "7 个自然日内彻底删除，法律要求留存的交易记录除外",
        "已摘录原文",
        "以“自然日”为口径；交易记录留存为例外，需核对留存范围与期限",
    ),
    ("账号注销后数据处理时限", "丙平台"): (
        "第 7.3 条",
        "尽快处理",
        "已摘录原文（无具体天数）",
        "时限表述不可量化，无法作为考核口径，需核查是否另有细则或 SLA 文件",
    ),
    ("账号注销后数据处理时限", "丁平台"): (
        "第 6.2 条",
        "15 个自然日内完成删除或匿名化",
        "已摘录原文",
        "以“自然日”为口径；与甲平台“工作日”口径不可直接并列比较",
    ),
    ("AI 模型训练", "甲平台"): (
        "第 5.3 条",
        "默认可使用脱敏交互日志优化模型，用户可在隐私中心退出",
        "已摘录原文",
        "默认使用 + 可退出（opt-out）；需核对退出入口位置与实际生效范围",
    ),
    ("AI 模型训练", "乙平台"): (
        "无（本次抽查全文未见）",
        "关于是否将数据用于 AI 模型训练，全文未找到明确说明",
        "未见相关条款",
        "属证据缺口，不等同于“不存在”；须扩大检索范围后二次取证方可定论",
    ),
    ("AI 模型训练", "丙平台"): (
        "第 6.1 条",
        "用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关",
        "已摘录原文",
        "可用于训练且未提供单独退出开关（无 opt-out 路径）",
    ),
    ("AI 模型训练", "丁平台"): (
        "第 5.5 条",
        "绝不将用户私人对话与上传文档用于基础模型训练",
        "已摘录原文",
        "明示禁止用于基础模型训练；需核对“基础模型”定义及是否存在例外情形",
    ),
    ("未成年人（未满 14 周岁）条款", "甲平台"): (
        "第 7.1 条",
        "未满 14 周岁须监护人实名验证同意",
        "已摘录原文",
        "以监护人实名验证同意为路径；需核对验证方式及证据留存",
    ),
    ("未成年人（未满 14 周岁）条款", "乙平台"): (
        "第 9.1 条",
        "未满 14 周岁不提供注册服务",
        "已摘录原文",
        "以拒绝注册实现年龄保护；需核对年龄识别与拦截手段",
    ),
    ("未成年人（未满 14 周岁）条款", "丙平台"): (
        "第 10.1 条",
        "未满 14 周岁须监护人书面或线上确认",
        "已摘录原文",
        "监护人书面或线上确认；需核对两种方式各自的证据留存要求",
    ),
    ("未成年人（未满 14 周岁）条款", "丁平台"): (
        "无（本次抽查全文未见）",
        "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款",
        "未见相关条款",
        "属证据缺口；须核查是否存在《儿童个人信息保护规则》等单独文件后方可定论",
    ),
}

GAPS = [
    (
        "乙平台",
        "AI 模型训练",
        "本次抽查全文未见是否将数据用于 AI 模型训练的明确说明",
        "复核线上全文（含附件、子政策、FAQ、历史版本），出具“确无条款”或“存在条款”的书面结论",
        "高",
    ),
    (
        "丁平台",
        "未成年人（未满 14 周岁）条款",
        "当前版本未见针对 14 周岁以下未成年人的独立条款",
        "核查是否另有《儿童个人信息保护规则》等单独文件，并确认其与主协议的适用关系",
        "高",
    ),
    (
        "丙平台",
        "数据存储地与跨境传输",
        "仅写“境内外关联公司服务器”，未说明跨境单独授权机制",
        "核查附件与子政策，确认是否存在跨境授权安排或告知机制",
        "高",
    ),
    (
        "丙平台",
        "账号注销后数据处理时限",
        "时限表述为“尽快处理”，无具体天数",
        "核查是否另有服务细则、SLA 或操作说明文件",
        "中",
    ),
    (
        "甲平台",
        "第三方共享",
        "第三方共享为默认勾选同意",
        "实测设置中关闭路径是否可达、关闭后是否影响基础功能，并留痕截图",
        "高",
    ),
    (
        "四家平台",
        "全维度（版本一致性）",
        "摘录均来自文本标题所载版本，未与线上现行版本逐字比对",
        "逐平台抓取线上现行文本，与摘录版本比对并留存 PDF / 截图",
        "高",
    ),
    (
        "甲平台 / 丁平台",
        "账号注销后数据处理时限",
        "甲为“工作日”口径，丁为“自然日”口径，不可直接并列",
        "统一为自然日后换算比较，并核对时限起算时点（申请日 / 受理日 / 完成日）",
        "中",
    ),
    (
        "乙平台",
        "数据存储地与跨境传输",
        "“海外业务按 GDPR 标准分区域存储”未说明是否设置跨境单独授权",
        "核查是否设置跨境单独授权与告知环节，并确认适用法域",
        "中",
    ),
]

NOTES = [
    ("表名", "竞品隐私合规条款对照汇总表"),
    ("编制目的", "供法务合规部对 4 家竞品公开隐私政策逐条核查取证与留档备案"),
    ("读者", "法务合规部核查人、复核人及备案归档人员"),
    ("数据来源", "4 家竞品公开隐私政策文本的人工抽查摘录，非线上原文抓取"),
    ("抽查平台", "甲平台、乙平台、丙平台、丁平台"),
    (
        "抽查维度",
        "数据存储地与跨境传输；第三方共享；账号注销后数据处理时限；AI 模型训练；未成年人（未满 14 周岁）条款",
    ),
    ("抽录条数", "5 个维度 x 4 家平台 = 20 条；其中 18 条已摘录原文，2 条在本次抽查范围内未见相关条款"),
    ("摘录性质", "逐字原文摘录，未作法律定性；“口径提示”仅为描述性归纳，不构成合规结论"),
    ("证据状态", "本表未附证物，所有条款号与原文均需在核查阶段回原文取证并回填证物编号"),
    (
        "重要边界",
        "“全文未找到 / 未见相关条款”仅代表本次抽查检索范围内未见，不等同于“不存在”，须二次取证后方可定论",
    ),
    ("单位口径", "甲平台为“工作日”，乙、丁平台为“自然日”，丙平台未量化；跨平台比较前须统一口径"),
    ("时效提示", "各平台生效日期介于 2025-11-20 至 2026-08-01；核查时须以线上现行版本为准"),
    ("空列说明", "证物编号、取证人、取证日期、版本一致性核验、核查结论、留档编号由核查环节填写"),
    ("编制日期", "2026-11-27"),
    ("编制人", "待填"),
    ("复核人", "待填"),
    ("归档编号", "待填"),
]

THIN = Side(style="thin", color="B0B0B0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(bold=True, color="FFFFFF", size=11)
DIM_FILL = PatternFill("solid", fgColor="DCE6F1")
MISS_FILL = PatternFill("solid", fgColor="FCE4D6")
TOP_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)
CTR_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)


def style_header(ws, row=1, ncols=None):
    ncols = ncols or ws.max_column
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = CTR_WRAP
        cell.border = BORDER
    ws.row_dimensions[row].height = 26


def set_widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


wb = Workbook()

# ---------- Sheet 1: 对照汇总表 ----------
ws1 = wb.active
ws1.title = "对照汇总表"
ws1.append(["合规维度"] + [f"{p}" for p in PLATFORMS])
style_header(ws1, 1, 5)

ws1.append(["政策文件"] + [META[p][0] for p in PLATFORMS])
ws1.append(["版本"] + [META[p][1] for p in PLATFORMS])
ws1.append(["生效日期"] + [META[p][2] for p in PLATFORMS])
for dim in DIMS:
    row = [dim]
    for p in PLATFORMS:
        clause, quote, status, _note = CELLS[(dim, p)]
        if clause.startswith("第"):
            m = re.search(r"（(.+?)）", status)
            row.append(f"{clause}：{quote}" + (f"（{m.group(1)}）" if m else ""))
        else:
            row.append(f"{quote}（本次抽查未见相关条款）")
    ws1.append(row)

set_widths(ws1, [26, 40, 40, 40, 40])
ws1.freeze_panes = "B2"
for r in range(2, ws1.max_row + 1):
    ws1.row_dimensions[r].height = 20 if r <= 4 else 62
    for c in range(1, 6):
        cell = ws1.cell(row=r, column=c)
        cell.border = BORDER
        cell.alignment = TOP_WRAP if c > 1 else Alignment(horizontal="left", vertical="top", wrap_text=True)
        if c == 1:
            cell.fill = DIM_FILL
            cell.font = Font(bold=True)
        if r >= 5:
            v = str(cell.value)
            if any(k in v for k in ("未见", "未说明", "未写", "无具体", "表述笼统", "无（")):
                cell.fill = MISS_FILL

# ---------- Sheet 2: 逐条核查台账 ----------
ws2 = wb.create_sheet("逐条核查台账")
hdr2 = [
    "序号",
    "平台",
    "政策文件",
    "版本 / 生效日",
    "合规维度",
    "条款号",
    "原文摘录",
    "摘录状态",
    "口径提示 / 风险标记",
    "证物编号",
    "取证人",
    "取证日期",
    "版本一致性核验",
    "核查结论",
    "留档编号",
]
ws2.append(hdr2)
style_header(ws2, 1, len(hdr2))

idx = 0
for p in PLATFORMS:
    for dim in DIMS:
        idx += 1
        clause, quote, status, note = CELLS[(dim, p)]
        ws2.append(
            [
                idx,
                p,
                META[p][0],
                f"{META[p][1]} / {META[p][2]}",
                dim,
                clause,
                quote,
                status,
                note,
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )

set_widths(ws2, [6, 9, 24, 20, 21, 16, 50, 16, 44, 12, 10, 12, 16, 16, 12])
ws2.freeze_panes = "C2"
ws2.auto_filter.ref = f"A1:O{ws2.max_row}"
for r in range(2, ws2.max_row + 1):
    ws2.row_dimensions[r].height = 58
    for c in range(1, len(hdr2) + 1):
        cell = ws2.cell(row=r, column=c)
        cell.border = BORDER
        cell.alignment = CTR_WRAP if c in (1, 2, 8, 10, 11, 12, 13, 14, 15) else TOP_WRAP
        if c == 8 and cell.value == "未见相关条款":
            cell.fill = MISS_FILL
            cell.font = Font(bold=True, color="C00000")
        if c in (2, 5):
            cell.font = Font(bold=(c == 2))

# ---------- Sheet 3: 缺口与待核查清单 ----------
ws3 = wb.create_sheet("缺口与待核查清单")
hdr3 = ["序号", "平台", "涉及维度", "缺口 / 待核查事项", "建议取证动作", "优先级", "核查状态", "备注"]
ws3.append(hdr3)
style_header(ws3, 1, len(hdr3))
for i, (p, dim, issue, action, pri) in enumerate(GAPS, start=1):
    ws3.append([i, p, dim, issue, action, pri, "待核查", ""])

set_widths(ws3, [6, 14, 24, 42, 48, 8, 10, 20])
ws3.freeze_panes = "A2"
ws3.auto_filter.ref = f"A1:H{ws3.max_row}"
for r in range(2, ws3.max_row + 1):
    ws3.row_dimensions[r].height = 46
    for c in range(1, len(hdr3) + 1):
        cell = ws3.cell(row=r, column=c)
        cell.border = BORDER
        cell.alignment = CTR_WRAP if c in (1, 2, 6, 7) else TOP_WRAP
        if c == 6 and cell.value == "高":
            cell.font = Font(bold=True, color="C00000")

# ---------- Sheet 4: 编制说明与留痕规则 ----------
ws4 = wb.create_sheet("编制说明")
ws4.append(["项目", "内容"])
style_header(ws4, 1, 2)
for k, v in NOTES:
    ws4.append([k, v])
set_widths(ws4, [18, 96])
ws4.freeze_panes = "A2"
for r in range(2, ws4.max_row + 1):
    ws4.row_dimensions[r].height = 30
    for c in (1, 2):
        cell = ws4.cell(row=r, column=c)
        cell.border = BORDER
        cell.alignment = TOP_WRAP
        if c == 1:
            cell.fill = DIM_FILL
            cell.font = Font(bold=True)

wb.save(OUT)
print("saved:", OUT)
print("sheets:", wb.sheetnames)
print("sheet1 rows:", ws1.max_row, "sheet2 rows:", ws2.max_row, "sheet3 rows:", ws3.max_row, "sheet4 rows:", ws4.max_row)
