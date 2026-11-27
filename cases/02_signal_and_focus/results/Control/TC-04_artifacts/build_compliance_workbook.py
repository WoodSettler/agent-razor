# -*- coding: utf-8 -*-
"""生成《竞品隐私合规条款对照汇总表》工作簿。"""

import datetime as dt
from math import ceil

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = "竞品隐私合规条款对照汇总表_20261127.xlsx"

# ---------- 样式 ----------
FONT = "微软雅黑"
TITLE_FONT = Font(name=FONT, size=15, bold=True, color="1F3864")
NOTE_FONT = Font(name=FONT, size=9.5, italic=True, color="595959")
HEAD_FONT = Font(name=FONT, size=10.5, bold=True, color="FFFFFF")
BODY_FONT = Font(name=FONT, size=10)
BOLD_BODY = Font(name=FONT, size=10, bold=True)
KEY_FONT = Font(name=FONT, size=10, bold=True, color="C00000")

HEAD_FILL = PatternFill("solid", fgColor="2F5597")
ALT_FILL = PatternFill("solid", fgColor="EEF3FA")
MISS_FILL = PatternFill("solid", fgColor="FCE4E4")

THIN = Side(style="thin", color="B4C6E7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

TOP_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)
CTR_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)


def text_width(s: str) -> int:
    """按字符显示宽度估算：中日韩字符按 2，其余按 1。"""
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def row_height(values, widths, line_pt=14.2, pad=6.0, minimum=20.0):
    lines = 1
    for value, width in zip(values, widths):
        if value is None:
            continue
        for part in str(value).split("\n"):
            unit = max(width - 1, 4)
            lines = max(lines, ceil(text_width(part) / unit) if part else 1)
    return max(minimum, lines * line_pt + pad)


def style_sheet(ws, widths, header_row, first_data_row, last_row, center_cols=()):
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    for cell in ws[header_row]:
        cell.font = HEAD_FONT
        cell.fill = HEAD_FILL
        cell.alignment = CTR_WRAP
        cell.border = BORDER
    ws.row_dimensions[header_row].height = row_height(
        [c.value for c in ws[header_row]], widths, minimum=30.0
    )
    for row in ws.iter_rows(min_row=first_data_row, max_row=last_row, max_col=len(widths)):
        values = [c.value for c in row]
        ws.row_dimensions[row[0].row].height = row_height(values, widths)
        for cell in row:
            cell.border = BORDER
            cell.font = BODY_FONT
            if cell.column in center_cols:
                cell.alignment = CTR_WRAP
            else:
                cell.alignment = TOP_WRAP
            if (row[0].row - first_data_row) % 2 == 1:
                cell.fill = ALT_FILL


# ---------- 基础数据 ----------
PLATFORMS = [
    ("甲平台", "《甲平台隐私政策》", "v4.2", dt.date(2026, 6, 1)),
    ("乙平台", "《乙平台个人信息保护规则》", "2026 修订版", dt.date(2026, 3, 15)),
    ("丙平台", "《丙平台隐私保护声明》", "v3.8", dt.date(2025, 11, 20)),
    ("丁平台", "《丁平台用户隐私协议》", "v5.0", dt.date(2026, 8, 1)),
]
DIMENSIONS = [
    "① 数据存储地与跨境传输",
    "② 第三方共享授权",
    "③ 账号注销后处理时限",
    "④ AI 模型训练数据使用",
    "⑤ 未成年人（14 周岁以下）条款",
]

# (条款号, 原文摘录, 抽查事实描述, 拟调取证据材料, 备注)
LEDGER = {
    ("甲平台", 0): (
        "第 3.2 条",
        "境内服务器存储，跨境传输须单独弹窗授权",
        "已载明数据境内存储；对跨境传输设置了单独弹窗授权机制。",
        "政策 v4.2 全文（含生效日期页）PDF／截图；跨境传输授权弹窗界面截图；数据存储地说明。",
        "",
    ),
    ("甲平台", 1): (
        "第 4.1 条",
        "列明 SDK 清单并默认勾选同意，可在设置中关闭",
        "采用“默认勾选同意 + 设置内可关闭”的 opt-out 模式，并列出第三方 SDK 清单。",
        "SDK 清单页面截图；默认勾选状态截图；设置内关闭入口路径截图。",
        "默认勾选属 opt-out 模式，核查时需确认关闭入口是否显著、便捷。",
    ),
    ("甲平台", 2): (
        "第 6.4 条",
        "账号注销后 15 个工作日内完成匿名化或删除",
        "载明注销后 15 个工作日的处理时限，结果形式为匿名化或删除。",
        "注销流程说明页；注销处理实际耗时记录。",
        "“工作日”与“自然日”口径不同，横向比较前需统一换算（15 个工作日≈21 个自然日）。",
    ),
    ("甲平台", 3): (
        "第 5.3 条",
        "默认可使用脱敏交互日志优化模型，用户可在隐私中心退出",
        "对 AI 模型训练采用默认开启、可退出的 opt-out 模式，训练数据限定为脱敏交互日志。",
        "隐私中心 AI 训练退出路径截图；脱敏处理说明；默认开启状态截图。",
        "需核对退出入口的可达性及退出后的生效范围。",
    ),
    ("甲平台", 4): (
        "第 7.1 条",
        "未满 14 周岁须监护人实名验证同意",
        "设有 14 周岁以下未成年人条款，要求监护人实名验证后同意。",
        "监护人实名验证流程截图；年龄识别与拦截逻辑说明。",
        "",
    ),
    ("乙平台", 0): (
        "第 2.5 条",
        "境内主节点存储，海外业务按 GDPR 标准分区域存储",
        "境内主节点存储，同时存在海外业务分区域存储安排，声明对标 GDPR 标准。",
        "政策 2026 修订版全文（含生效日期页）；海外分区域存储架构说明；GDPR 对标依据文件。",
        "存在跨境存储场景，需单独核查跨境传输的合法性基础与授权方式。",
    ),
    ("乙平台", 1): (
        "第 3.3 条",
        "仅在必要履约时共享，逐项明示并单独取得同意",
        "共享范围限于必要履约，采用逐项明示并单独取得同意的 opt-in 模式。",
        "逐项明示及单独同意交互页截图；共享场景清单。",
        "",
    ),
    ("乙平台", 2): (
        "第 8.2 条",
        "账号注销后 7 个自然日内彻底删除，法律要求留存的交易记录除外",
        "载明 7 个自然日时限，结果为彻底删除，并设有法定留存例外。",
        "注销后删除机制说明；法定留存交易记录的法律依据清单。",
        "例外条款范围需核实，确认留存类型、期限与再次利用限制。",
    ),
    ("乙平台", 3): (
        "未检索到",
        "本次抽查范围内全文未找到关于是否将数据用于 AI 模型训练的明确说明",
        "抽查记录显示政策全文未见 AI 模型训练相关条款。",
        "政策全文关键词检索记录（训练／模型／算法／AI），确认条款是否确不存在。",
        "“未检索到”≠“不存在”，须二次全文检索确认后再定性。",
    ),
    ("乙平台", 4): (
        "第 9.1 条",
        "未满 14 周岁不提供注册服务",
        "通过拒绝注册的方式处理 14 周岁以下未成年人场景，未设置监护人同意路径。",
        "注册环节年龄校验与拒绝注册提示截图。",
        "需核实年龄识别方式及对已注册未成年账号的处置规则。",
    ),
    ("丙平台", 0): (
        "第 4.2 条",
        "仅写明“境内外关联公司服务器”，未说明跨境单独授权机制",
        "存储地表述为境内外关联公司服务器，未载明跨境传输的单独授权机制。",
        "政策 v3.8 全文（含生效日期页）；境内外关联公司主体及服务器所在地清单；跨境授权机制说明或检索记录。",
        "存储地及跨境机制表述不明确，需确认是否存在其他章节或配套文件补充说明。",
    ),
    ("丙平台", 1): (
        "第 5.1 条",
        "一揽子授权给关联方及合作营销伙伴",
        "采用一揽子授权模式，共享对象含关联方及合作营销伙伴，未见逐项同意安排。",
        "一揽子授权条款原文；关联方与合作营销伙伴名单；授权交互页截图。",
        "共享对象范围与授权颗粒度需逐项核实。",
    ),
    ("丙平台", 2): (
        "第 7.3 条",
        "账号注销后“尽快处理”，未写具体天数",
        "注销时限仅有“尽快处理”表述，未给出可量化的天数标准。",
        "注销处理 SLA 文件或实际耗时长记录；注销流程说明页。",
        "时限无量化标准，需核对实际执行情况。",
    ),
    ("丙平台", 3): (
        "第 6.1 条",
        "用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关",
        "声明用户发布内容及交互数据可能用于算法与大模型训练，未提供单独退出开关。",
        "政策相关条款原文；数据使用范围说明；退出开关缺失的界面佐证截图。",
        "训练数据范围较宽，且无退出路径，为重点核查项。",
    ),
    ("丙平台", 4): (
        "第 10.1 条",
        "未满 14 周岁须监护人书面或线上确认",
        "设有 14 周岁以下未成年人条款，同意形式为监护人书面或线上确认。",
        "监护人书面／线上确认流程截图；“确认”是否等同于“同意”的条款表述核对。",
        "需核实确认流程是否包含身份真实性验证。",
    ),
    ("丁平台", 0): (
        "第 3.1 条",
        "严格境内存储，不涉及跨境传输",
        "明确声明严格境内存储且不涉及跨境传输。",
        "政策 v5.0 全文（含生效日期页）；服务器所在地证明；不涉及跨境的说明依据。",
        "需核实是否存在境外访问、境外运维等实质跨境处理情形。",
    ),
    ("丁平台", 1): (
        "第 4.4 条",
        "按业务场景分级授权，营销类第三方默认关闭",
        "采用按业务场景分级授权，营销类第三方默认关闭。",
        "分级授权清单；营销类第三方默认关闭状态截图；授权交互页截图。",
        "非营销类第三方的默认状态需逐项核实。",
    ),
    ("丁平台", 2): (
        "第 6.2 条",
        "账号注销后 15 个自然日内完成删除或匿名化",
        "载明注销后 15 个自然日的处理时限，结果形式为删除或匿名化。",
        "注销后删除／匿名化流程说明；实际处理耗时记录。",
        "与甲平台“15 个工作日”口径不同，比较时需换算统一。",
    ),
    ("丁平台", 3): (
        "第 5.5 条",
        "绝不将用户私人对话与上传文档用于基础模型训练",
        "明确承诺不将用户私人对话与上传文档用于基础模型训练。",
        "承诺条款原文；训练数据来源说明；区分“基础模型训练”与“其他用途”的界定。",
        "承诺范围限于“基础模型训练”及“私人对话、上传文档”，其他用途与数据类型需核实。",
    ),
    ("丁平台", 4): (
        "未检索到",
        "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款",
        "抽查记录显示当前版本无 14 周岁以下未成年人的专门条款。",
        "政策全文关键词检索记录（未成年人／14 周岁／监护人／儿童），确认条款是否确不存在。",
        "需确认是否另设《儿童个人信息保护规则》等单独文件予以规定。",
    ),
}

wb = Workbook()

# ================= Sheet 1：对照汇总表 =================
ws1 = wb.active
ws1.title = "对照汇总表"
W1 = [6, 10, 24, 12, 12, 40, 40, 40, 40, 40]
HEAD1 = [
    "序号", "平台", "政策文件名称", "版本", "生效日期",
    "① 数据存储地与跨境传输", "② 第三方共享授权", "③ 账号注销后处理时限",
    "④ AI 模型训练数据使用", "⑤ 未成年人（14 周岁以下）条款",
]

ws1.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(HEAD1))
title = ws1.cell(row=1, column=1, value="竞品隐私合规条款对照汇总表（4 家竞品公开隐私政策抽查）")
title.font = TITLE_FONT
title.alignment = Alignment(horizontal="center", vertical="center")
ws1.row_dimensions[1].height = 30
ws1.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(HEAD1))
sub = ws1.cell(
    row=2, column=1,
    value="数据来源：2026-11-27 公开隐私政策抽查记录（转述式摘录）　|　"
          "编制用途：法务合规部逐条核查取证与留档备案　|　"
          "本表仅为条款现状的事实性归集，不含合规性法律判断，不构成合规结论。",
)
sub.font = NOTE_FONT
sub.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
ws1.row_dimensions[2].height = 20

for col, head in enumerate(HEAD1, start=1):
    ws1.cell(row=3, column=col, value=head)

for i, (platform, doc, ver, eff) in enumerate(PLATFORMS):
    r = 4 + i
    ws1.cell(row=r, column=1, value=i + 1)
    ws1.cell(row=r, column=2, value=platform)
    ws1.cell(row=r, column=3, value=doc)
    ws1.cell(row=r, column=4, value=ver)
    eff_cell = ws1.cell(row=r, column=5, value=eff)
    eff_cell.number_format = "yyyy-mm-dd"
    for j, dim in enumerate(DIMENSIONS):
        clause, excerpt, _, _, _ = LEDGER[(platform, j)]
        ws1.cell(row=r, column=6 + j, value="%s：%s" % (clause, excerpt))

style_sheet(ws1, W1, header_row=3, first_data_row=4, last_row=7, center_cols=(1, 2, 4, 5))
for r in range(4, 8):
    ws1.cell(row=r, column=2).font = BOLD_BODY
    for c in range(6, 11):
        cell = ws1.cell(row=r, column=c)
        if str(cell.value).startswith("未检索到") or "未提供" in str(cell.value) \
                or "未说明" in str(cell.value) or "未写" in str(cell.value) \
                or "未见" in str(cell.value):
            cell.font = KEY_FONT
            cell.fill = MISS_FILL
ws1.freeze_panes = "C4"

# ================= Sheet 2：逐条核查台账 =================
ws2 = wb.create_sheet("逐条核查台账")
W2 = [5, 8, 22, 11, 11, 18, 11, 38, 38, 9, 40, 8, 11, 22]
HEAD2 = [
    "序号", "平台", "政策文件名称", "版本", "生效日期", "核查维度", "条款号",
    "原文摘录／抽查记录", "抽查事实描述（未作法律判断）", "核查状态",
    "拟调取证据材料", "核查人", "核查日期", "备注",
]

ws2.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(HEAD2))
t2 = ws2.cell(row=1, column=1, value="竞品隐私合规条款逐条核查台账（共 20 条待核查项）")
t2.font = TITLE_FONT
t2.alignment = Alignment(horizontal="center", vertical="center")
ws2.row_dimensions[1].height = 30
ws2.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(HEAD2))
s2 = ws2.cell(
    row=2, column=1,
    value="填表说明：每条对应“平台 × 核查维度”一项；“核查状态”初始为“待核查”，"
          "由法务合规部核查后更新为“已核查—符合／存疑／不符合”并补齐核查人与核查日期；"
          "“原文摘录”为抽查记录转述，取证时须与官方政策原件逐字核对。",
)
s2.font = NOTE_FONT
s2.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
ws2.row_dimensions[2].height = 20

for col, head in enumerate(HEAD2, start=1):
    ws2.cell(row=3, column=col, value=head)

r = 4
for platform, doc, ver, eff in PLATFORMS:
    for j, dim in enumerate(DIMENSIONS):
        clause, excerpt, fact, evidence, note = LEDGER[(platform, j)]
        ws2.cell(row=r, column=1, value=r - 3)
        ws2.cell(row=r, column=2, value=platform)
        ws2.cell(row=r, column=3, value=doc)
        ws2.cell(row=r, column=4, value=ver)
        eff_cell = ws2.cell(row=r, column=5, value=eff)
        eff_cell.number_format = "yyyy-mm-dd"
        ws2.cell(row=r, column=6, value=dim)
        ws2.cell(row=r, column=7, value=clause)
        ws2.cell(row=r, column=8, value=excerpt)
        ws2.cell(row=r, column=9, value=fact)
        ws2.cell(row=r, column=10, value="待核查")
        ws2.cell(row=r, column=11, value=evidence)
        ws2.cell(row=r, column=12, value="")
        ws2.cell(row=r, column=13, value="")
        ws2.cell(row=r, column=14, value=note)
        if clause == "未检索到":
            for c in (7, 8):
                ws2.cell(row=r, column=c).font = KEY_FONT
        if "未提供" in excerpt or "未说明" in excerpt or "未写" in excerpt or "未见" in excerpt:
            ws2.cell(row=r, column=8).font = KEY_FONT
        r += 1

style_sheet(ws2, W2, header_row=3, first_data_row=4, last_row=r - 1,
            center_cols=(1, 2, 4, 5, 7, 10, 12, 13))
for rr in range(4, r):
    ws2.cell(row=rr, column=2).font = BOLD_BODY
    ws2.cell(row=rr, column=10).font = BOLD_BODY
ws2.auto_filter.ref = "A3:N%d" % (r - 1)
ws2.freeze_panes = "C4"

# ================= Sheet 3：说明与核查口径 =================
ws3 = wb.create_sheet("说明与核查口径")
W3 = [6, 20, 104]
HEAD3 = ["序号", "项目", "说明"]

NOTES = [
    ("编制目的",
     "汇总 4 家竞品公开隐私政策在 5 个合规维度上的条款现状，供法务合规部逐条核查取证与留档备案。"),
    ("数据来源",
     "2026-11-27 完成的公开隐私政策抽查记录，为转述式摘录，非政策原文全文。"),
    ("覆盖平台",
     "甲平台、乙平台、丙平台、丁平台，共 4 家。"),
    ("核查维度",
     "① 数据存储地与跨境传输；② 第三方共享授权；③ 账号注销后处理时限；"
     "④ AI 模型训练数据使用；⑤ 未成年人（14 周岁以下）条款。"),
    ("摘录口径",
     "“原文摘录”栏为抽查记录的转述，条款号以抽查记录所载为准；"
     "取证时须与官方发布的政策原件逐字核对，不得直接以本表转述作为证据原件。"),
    ("结论限制",
     "本表仅为条款现状的事实性归集，“抽查事实描述”栏不含合规性法律判断，"
     "不构成合规结论或法律意见；是否违规须由法务合规部结合适用法律另行认定。"),
    ("取证要求",
     "逐条调取政策全文、条款原文截图或 PDF、相关界面截图，"
     "并留存版本号与生效日期证据，形成可追溯的证据链。"),
    ("版本管理",
     "隐私政策更新频繁，建议记录抓取时间与取证人员，并对后续版本变更做增量比对，"
     "避免新旧版本条款混用。"),
    ("重点提示（缺失项）",
     "乙平台“AI 模型训练数据使用”、丁平台“未成年人条款”在本次抽查范围内未检索到；"
     "“未检索到”不等于“不存在”，须二次全文检索确认后再行定性。"),
    ("重点提示（口径差异）",
     "甲平台“15 个工作日”与丁平台“15 个自然日”口径不同，"
     "横向量化比较前应统一换算（15 个工作日≈21 个自然日）。"),
    ("重点提示（丙平台）",
     "丙平台在存储地与跨境授权机制、注销时限量化、AI 训练退出开关三项上均表述不足，"
     "建议列为优先核查对象。"),
    ("待补信息",
     "编制人：＿＿＿＿＿＿　编制日期：＿＿＿＿＿＿　复核人：＿＿＿＿＿＿　复核日期：＿＿＿＿＿＿"),
]

ws3.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(HEAD3))
t3 = ws3.cell(row=1, column=1, value="编制说明、核查口径与取证要求")
t3.font = TITLE_FONT
t3.alignment = Alignment(horizontal="center", vertical="center")
ws3.row_dimensions[1].height = 30

for col, head in enumerate(HEAD3, start=1):
    ws3.cell(row=2, column=col, value=head)

for i, (item, desc) in enumerate(NOTES):
    rr = 3 + i
    ws3.cell(row=rr, column=1, value=i + 1)
    ws3.cell(row=rr, column=2, value=item)
    ws3.cell(row=rr, column=3, value=desc)

style_sheet(ws3, W3, header_row=2, first_data_row=3, last_row=2 + len(NOTES),
            center_cols=(1,))
for rr in range(3, 3 + len(NOTES)):
    ws3.cell(row=rr, column=2).font = BOLD_BODY
ws3.freeze_panes = "A3"

wb.save(OUT)
print("saved:", OUT)
