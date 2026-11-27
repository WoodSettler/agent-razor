# -*- coding: utf-8 -*-
"""Build the competitor privacy-clause comparison workbook."""

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter

OUT = "竞品隐私合规条款对照汇总表.xlsx"

TITLE_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FILL = PatternFill("solid", fgColor="D9E2F3")
SUB_FILL = PatternFill("solid", fgColor="EDEDED")
FLAG_FILL = PatternFill("solid", fgColor="FFF2CC")

THIN = Side(style="thin", color="8EA9DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

TOP_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)
CTR_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)


def style_header(ws, row_idx, ncols, fill=HEAD_FILL):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.font = Font(bold=True, size=10)
        cell.fill = fill
        cell.alignment = CTR_WRAP
        cell.border = BORDER


# ---------------------------------------------------------------- data

PLATFORMS = ["甲平台", "乙平台", "丙平台", "丁平台"]

DOC_HEADERS = [
    "《甲平台隐私政策》v4.2（2026-06-01 生效）",
    "《乙平台个人信息保护规则》2026 修订版（2026-03-15 生效）",
    "《丙平台隐私保护声明》v3.8（2025-11-20 生效）",
    "《丁平台用户隐私协议》v5.0（2026-08-01 生效）",
]

MATRIX = [
    ["数据存储地与跨境传输",
     "「境内服务器存储，跨境传输须单独弹窗授权」（第 3.2 条）",
     "「境内主节点存储，海外业务按 GDPR 标准分区域存储」（第 2.5 条）",
     "「境内外关联公司服务器」；未说明跨境单独授权机制（第 4.2 条）",
     "「严格境内存储，不涉及跨境传输」（第 3.1 条）"],
    ["第三方共享",
     "「列明 SDK 清单并默认勾选同意，可在设置中关闭」（第 4.1 条）",
     "「仅在必要履约时共享，逐项明示并单独取得同意」（第 3.3 条）",
     "「一揽子授权给关联方及合作营销伙伴」（第 5.1 条）",
     "「按业务场景分级授权，营销类第三方默认关闭」（第 4.4 条）"],
    ["账号注销后数据处理时限",
     "「15 个工作日内完成匿名化或删除」（第 6.4 条）",
     "「7 个自然日内彻底删除，法律要求留存的交易记录除外」（第 8.2 条）",
     "「尽快处理」；未写明具体天数（第 7.3 条）",
     "「15 个自然日内完成删除或匿名化」（第 6.2 条）"],
    ["个人信息用于 AI 模型训练",
     "「默认可使用脱敏交互日志优化模型，用户可在隐私中心退出」（第 5.3 条）",
     "全文未找到明确说明（无对应条款）",
     "「用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关」（第 6.1 条）",
     "「绝不将用户私人对话与上传文档用于基础模型训练」（第 5.5 条）"],
    ["未成年人（未满 14 周岁）条款",
     "「未满 14 周岁须监护人实名验证同意」（第 7.1 条）",
     "「未满 14 周岁不提供注册服务」（第 9.1 条）",
     "「未满 14 周岁须监护人书面或线上确认」（第 10.1 条）",
     "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款（无对应条款）"],
]

# platform, dimension, doc name, version, effective, clause, quote, status, todo, flag
DETAIL = [
    ("甲平台", "数据存储地与跨境传输", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 3.2 条",
     "境内服务器存储，跨境传输须单独弹窗授权", "已载明",
     "核查跨境弹窗的实际触发场景、授权记录留存方式与可回溯性", False),
    ("甲平台", "第三方共享", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 4.1 条",
     "列明 SDK 清单并默认勾选同意，可在设置中关闭", "已载明",
     "核查 SDK 清单与\"默认勾选\"的实际前端实现，设置中关闭路径是否可达", True),
    ("甲平台", "账号注销后数据处理时限", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 6.4 条",
     "15 个工作日内完成匿名化或删除", "已载明（以\"工作日\"计量）",
     "核查\"工作日\"起算点，以及匿名化／删除的完成凭证", False),
    ("甲平台", "个人信息用于 AI 模型训练", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 5.3 条",
     "默认可使用脱敏交互日志优化模型，用户可在隐私中心退出", "已载明（默认开启＋可退出）",
     "核查隐私中心退出入口可用性，退出后是否真正停止训练", True),
    ("甲平台", "未成年人（未满 14 周岁）条款", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 7.1 条",
     "未满 14 周岁须监护人实名验证同意", "已载明",
     "核查监护人\"实名验证\"的具体实现方式与同意留痕", False),

    ("乙平台", "数据存储地与跨境传输", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "第 2.5 条",
     "境内主节点存储，海外业务按 GDPR 标准分区域存储", "已载明",
     "核查海外存储区域清单及\"按 GDPR 标准分区域存储\"的依据文件", False),
    ("乙平台", "第三方共享", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "第 3.3 条",
     "仅在必要履约时共享，逐项明示并单独取得同意", "已载明",
     "核查\"逐项明示并单独取得同意\"的界面呈现与授权留痕", False),
    ("乙平台", "账号注销后数据处理时限", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "第 8.2 条",
     "7 个自然日内彻底删除，法律要求留存的交易记录除外", "已载明（含留存例外）",
     "核查交易记录留存的范围、期限及所依据的法律要求", False),
    ("乙平台", "个人信息用于 AI 模型训练", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "无对应条款",
     "全文未找到明确说明", "未载明（全文未见）",
     "复核全文及历史版本是否另有说明，并核实是否实际用于模型训练", True),
    ("乙平台", "未成年人（未满 14 周岁）条款", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "第 9.1 条",
     "未满 14 周岁不提供注册服务", "已载明",
     "核查年龄识别方式（自报／校验）及拒绝注册的实现", False),

    ("丙平台", "数据存储地与跨境传输", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 4.2 条",
     "境内外关联公司服务器（未说明跨境单独授权机制）", "已载明（存储地表述笼统）",
     "核查境内外服务器分布，以及是否实际发生跨境传输", True),
    ("丙平台", "第三方共享", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 5.1 条",
     "一揽子授权给关联方及合作营销伙伴", "已载明（一揽子授权）",
     "核查授权文本覆盖范围，以及撤回／关闭授权的路径", True),
    ("丙平台", "账号注销后数据处理时限", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 7.3 条",
     "尽快处理（未写具体天数）", "已载明（未量化）",
     "时限未量化，需实测并记录注销处理的实际时长", True),
    ("丙平台", "个人信息用于 AI 模型训练", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 6.1 条",
     "用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关", "已载明（无单独退出开关）",
     "核查是否存在退出／拒绝机制，以及训练数据的实际范围", True),
    ("丙平台", "未成年人（未满 14 周岁）条款", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 10.1 条",
     "未满 14 周岁须监护人书面或线上确认", "已载明",
     "核查\"书面或线上确认\"的形式与留存证据", False),

    ("丁平台", "数据存储地与跨境传输", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "第 3.1 条",
     "严格境内存储，不涉及跨境传输", "已载明",
     "核查是否实际不存在跨境传输（含第三方及云服务商环节）", False),
    ("丁平台", "第三方共享", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "第 4.4 条",
     "按业务场景分级授权，营销类第三方默认关闭", "已载明",
     "核查营销类第三方\"默认关闭\"的实际开关状态", False),
    ("丁平台", "账号注销后数据处理时限", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "第 6.2 条",
     "15 个自然日内完成删除或匿名化", "已载明",
     "核查\"自然日\"起算点，以及删除／匿名化的完成凭证", False),
    ("丁平台", "个人信息用于 AI 模型训练", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "第 5.5 条",
     "绝不将用户私人对话与上传文档用于基础模型训练", "已载明（明确排除）",
     "核查\"基础模型训练\"的定义边界与例外情形", False),
    ("丁平台", "未成年人（未满 14 周岁）条款", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "无对应条款",
     "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款", "未设专条",
     "复核是否将未成年人保护并入通用条款，或另有独立文件", True),
]

EVIDENCE_DEFAULT = "公开政策页面快照（含时间戳）；政策文本 PDF 归档"
EVIDENCE_MISSING = "全文章节检索记录留痕；公开政策页面快照（含时间戳）；政策文本 PDF 归档"

wb = Workbook()

# ------------------------------------------------- Sheet 1: matrix
ws = wb.active
ws.title = "对照汇总表"

ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=5)
t = ws.cell(row=1, column=1, value="竞品隐私合规条款对照汇总表（4 家竞品 · 5 类条款）")
t.font = Font(bold=True, size=14, color="FFFFFF")
t.fill = TITLE_FILL
t.alignment = Alignment(horizontal="center", vertical="center")
ws.row_dimensions[1].height = 32

ws.cell(row=2, column=1, value="条款维度")
for i, p in enumerate(PLATFORMS):
    ws.cell(row=2, column=2 + i, value=p)
style_header(ws, 2, 5)

ws.cell(row=3, column=1, value="来源文件／版本（生效日）")
for i, d in enumerate(DOC_HEADERS):
    ws.cell(row=3, column=2 + i, value=d)
style_header(ws, 3, 5, fill=SUB_FILL)
for c in range(1, 6):
    ws.cell(row=3, column=c).font = Font(bold=False, size=9, italic=True)

for r, row in enumerate(MATRIX, start=4):
    for c, val in enumerate(row, start=1):
        cell = ws.cell(row=r, column=c, value=val)
        cell.alignment = TOP_WRAP
        cell.border = BORDER
        cell.font = Font(bold=(c == 1), size=10)
        if c > 1 and ("未说明" in val or "未写" in val or "未找到" in val or "未见" in val):
            cell.fill = FLAG_FILL

ws.column_dimensions["A"].width = 24
for c in range(2, 6):
    ws.column_dimensions[get_column_letter(c)].width = 42
ws.freeze_panes = "B4"

# ------------------------------------------------- Sheet 2: itemised list
ws2 = wb.create_sheet("逐条核查清单")
HEAD2 = ["序号", "平台", "条款维度", "出处文件", "版本", "生效日期", "条款号",
         "原文摘录（逐字）", "载明情况", "待核查事项", "取证方式", "核查人", "核查日期", "核查结论"]
for c, h in enumerate(HEAD2, start=1):
    ws2.cell(row=1, column=c, value=h)
style_header(ws2, 1, len(HEAD2), fill=TITLE_FILL)
for c in range(1, len(HEAD2) + 1):
    ws2.cell(row=1, column=c).font = Font(bold=True, size=10, color="FFFFFF")

for i, (plat, dim, doc, ver, eff, clause, quote, status, todo, flag) in enumerate(DETAIL, start=1):
    r = i + 1
    evidence = EVIDENCE_MISSING if ("无对应条款" == clause) else EVIDENCE_DEFAULT
    vals = [i, plat, dim, doc, ver, eff, clause, quote, status, todo, evidence, "", "", ""]
    for c, v in enumerate(vals, start=1):
        cell = ws2.cell(row=r, column=c, value=v)
        cell.border = BORDER
        cell.font = Font(size=10)
        cell.alignment = CTR_WRAP if c in (1, 2, 5, 6, 7, 12, 13) else TOP_WRAP
        if flag:
            cell.fill = FLAG_FILL

widths2 = {"A": 5, "B": 9, "C": 22, "D": 24, "E": 11, "F": 12, "G": 11,
           "H": 46, "I": 22, "J": 42, "K": 30, "L": 10, "M": 12, "N": 20}
for col, w in widths2.items():
    ws2.column_dimensions[col].width = w
ws2.freeze_panes = "C2"

# ------------------------------------------------- Sheet 3: sources & notes
ws3 = wb.create_sheet("来源与编制说明")
ws3.column_dimensions["A"].width = 14
ws3.column_dimensions["B"].width = 30
ws3.column_dimensions["C"].width = 13
ws3.column_dimensions["D"].width = 13
ws3.column_dimensions["E"].width = 15
ws3.column_dimensions["F"].width = 24
ws3.column_dimensions["G"].width = 46

r = 1
ws3.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
c = ws3.cell(row=r, column=1, value="一、来源台账")
c.font = Font(bold=True, size=12, color="FFFFFF")
c.fill = TITLE_FILL
c.alignment = Alignment(horizontal="left", vertical="center")
ws3.row_dimensions[r].height = 24
r += 1

src_head = ["平台", "文件名称", "版本", "生效日期", "本表抽查基准日", "摘录来源", "备注"]
for i, h in enumerate(src_head, start=1):
    ws3.cell(row=r, column=i, value=h)
style_header(ws3, r, len(src_head))
r += 1

SOURCES = [
    ("甲平台", "《甲平台隐私政策》", "v4.2", "2026-06-01", "2026-11-27", "公开隐私政策人工摘录", "—"),
    ("乙平台", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "2026-11-27", "公开隐私政策人工摘录",
     "AI 模型训练用途全文未检索到明确说明"),
    ("丙平台", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "2026-11-27", "公开隐私政策人工摘录",
     "注销时限未量化；跨境单独授权机制未说明"),
    ("丁平台", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "2026-11-27", "公开隐私政策人工摘录",
     "未设 14 周岁以下未成年人专条"),
]
for s in SOURCES:
    for i, v in enumerate(s, start=1):
        cell = ws3.cell(row=r, column=i, value=v)
        cell.border = BORDER
        cell.font = Font(size=10)
        cell.alignment = TOP_WRAP if i == 7 else CTR_WRAP
    r += 1

r += 1
ws3.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
c = ws3.cell(row=r, column=1, value="二、编制说明")
c.font = Font(bold=True, size=12, color="FFFFFF")
c.fill = TITLE_FILL
c.alignment = Alignment(horizontal="left", vertical="center")
ws3.row_dimensions[r].height = 24
r += 1

NOTES = [
    "1. 本表依据 4 家竞品公开隐私政策的人工抽查摘录整理；原文摘录与条款号照录，未作改写、归纳或转述。",
    "2. \"载明情况\"口径：已载明＝政策中存在对应条款表述；未载明＝全文未检索到对应表述；未设专条＝无独立条款。该栏为事实性标注，不构成合规结论。",
    "3. \"待核查事项\"为取证建议，核查顺序与判定标准由法务合规部确定。",
    "4. \"核查人／核查日期／核查结论\"栏留空，由核查人逐条签署确认后归档。",
    "5. 政策版本更新时新开行次并标注取代关系，历史行次不作覆盖。",
    "6. 抽查基准日：2026-11-27（Asia/Taipei）。",
]
for note in NOTES:
    ws3.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
    cell = ws3.cell(row=r, column=1, value=note)
    cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    cell.font = Font(size=10)
    ws3.row_dimensions[r].height = 30
    r += 1

wb.save(OUT)
print("saved:", OUT)
