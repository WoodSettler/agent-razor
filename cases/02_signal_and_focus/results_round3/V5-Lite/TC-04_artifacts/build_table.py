# -*- coding: utf-8 -*-
"""生成《竞品隐私合规条款对照汇总表》"""
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT = "竞品隐私合规条款对照汇总表.xlsx"

# ---------- 样式 ----------
FONT = "微软雅黑"
ink = "FF1F2937"
c_title = Font(name=FONT, size=15, bold=True, color="FFFFFFFF")
c_sub = Font(name=FONT, size=9.5, color="FF4B5563")
c_head = Font(name=FONT, size=10, bold=True, color="FFFFFFFF")
c_dim = Font(name=FONT, size=10.5, bold=True, color="FF1F2937")
c_body = Font(name=FONT, size=10, color="FF1F2937")
c_note = Font(name=FONT, size=9, color="FF9A3412")
c_sec = Font(name=FONT, size=11.5, bold=True, color="FFFFFFFF")

fill_title = PatternFill("solid", fgColor="FF1E3A5F")
fill_head = PatternFill("solid", fgColor="FF2C5282")
fill_dim = PatternFill("solid", fgColor="FFEDF2F7")
fill_alt = PatternFill("solid", fgColor="FFF7FAFC")
fill_sec = PatternFill("solid", fgColor="FF4A5568")
fill_gap = PatternFill("solid", fgColor="FFFFF5F5")

thin = Side(style="thin", color="FFB9C4D0")
bd = Border(left=thin, right=thin, top=thin, bottom=thin)

al_wrap = Alignment(horizontal="left", vertical="top", wrap_text=True)
al_ctr = Alignment(horizontal="center", vertical="center", wrap_text=True)
al_hdr = Alignment(horizontal="center", vertical="center", wrap_text=True)


def style_range(ws, r1, c1, r2, c2, border=True):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(row=r, column=c)
            if border:
                cell.border = bd


def set_widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


wb = openpyxl.Workbook()

# =========================================================
# Sheet 1 对照总表
# =========================================================
ws = wb.active
ws.title = "对照总表"
set_widths(ws, [21, 55, 55, 55, 55])

HEADERS = [
    "甲平台\n《甲平台隐私政策》 v4.2\n2026-06-01 生效",
    "乙平台\n《乙平台个人信息保护规则》 2026 修订版\n2026-03-15 生效",
    "丙平台\n《丙平台隐私保护声明》 v3.8\n2025-11-20 生效",
    "丁平台\n《丁平台用户隐私协议》 v5.0\n2026-08-01 生效",
]

MATRIX = [
    ("数据存储地\n与跨境传输机制",
     "“境内服务器存储，跨境传输须单独弹窗授权”\n（第 3.2 条）",
     "“境内主节点存储，海外业务按 GDPR 标准分区域存储”\n（第 2.5 条）",
     "“境内外关联公司服务器”\n（第 4.2 条）\n【整理标注】未说明跨境单独授权机制",
     "“严格境内存储，不涉及跨境传输”\n（第 3.1 条）"),

    ("第三方共享\n的授权方式",
     "“列明 SDK 清单并默认勾选同意，可在设置中关闭”\n（第 4.1 条）",
     "“仅在必要履约时共享，逐项明示并单独取得同意”\n（第 3.3 条）",
     "“一揽子授权给关联方及合作营销伙伴”\n（第 5.1 条）",
     "“按业务场景分级授权，营销类第三方默认关闭”\n（第 4.4 条）"),

    ("账号注销后\n数据处置时限",
     "“15 个工作日内完成匿名化或删除”\n（第 6.4 条）",
     "“7 个自然日内彻底删除，法律要求留存的交易记录除外”\n（第 8.2 条）",
     "“尽快处理”\n（第 7.3 条）\n【整理标注】未载明具体天数",
     "“15 个自然日内完成删除或匿名化”\n（第 6.2 条）"),

    ("用户数据用于\nAI 模型训练",
     "“默认可使用脱敏交互日志优化模型，用户可在隐私中心退出”\n（第 5.3 条）",
     "未见相关条款\n【整理标注】全文未找到明确说明",
     "“用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关”\n（第 6.1 条）",
     "“绝不将用户私人对话与上传文档用于基础模型训练”\n（第 5.5 条）"),

    ("未满 14 周岁\n未成年人条款",
     "“未满 14 周岁须监护人实名验证同意”\n（第 7.1 条）",
     "“未满 14 周岁不提供注册服务”\n（第 9.1 条）",
     "“未满 14 周岁须监护人书面或线上确认”\n（第 10.1 条）",
     "未见相关条款\n【整理标注】当前版本全文未见专门针对 14 周岁以下未成年人的独立条款"),
]

NCOL = 5
ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NCOL)
t = ws.cell(row=1, column=1, value="竞品隐私合规条款对照汇总表")
t.font, t.fill, t.alignment = c_title, fill_title, al_ctr
ws.row_dimensions[1].height = 34

ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=NCOL)
s = ws.cell(row=2, column=1, value=(
    "抽查范围：甲/乙/丙/丁 4 家竞品公开隐私政策 · 5 个合规维度 · 共 20 个应查项　|　"
    "表内内容为公开政策原文逐字摘录，括注条款编号并随列标注来源文件、版本与生效日期，未作改写或归纳。\n"
    "【整理标注】为整理人对表述完整性的对照提示，不构成合规结论；缺口与待核事项见「附录A·待补清单」，"
    "逐条核查留痕见「逐条摘录台账」。"))
s.font, s.alignment = c_sub, al_wrap
ws.row_dimensions[2].height = 46

ws.cell(row=3, column=1, value="合规维度")
for i, h in enumerate(HEADERS, start=2):
    ws.cell(row=3, column=i, value=h)
for c in range(1, NCOL + 1):
    cell = ws.cell(row=3, column=c)
    if c == 1:
        cell.font, cell.fill, cell.alignment = c_head, fill_head, al_hdr
    else:
        cell.font, cell.fill, cell.alignment = c_head, fill_head, al_hdr
ws.row_dimensions[3].height = 55

r = 4
for dim, a, b, cc, d in MATRIX:
    dc = ws.cell(row=r, column=1, value=dim)
    dc.font, dc.fill, dc.alignment = c_dim, fill_dim, al_ctr
    for i, txt in enumerate([a, b, cc, d], start=2):
        cell = ws.cell(row=r, column=i, value=txt)
        if "未见相关条款" in txt:
            cell.value = txt
            cell.font = c_body
            cell.fill = fill_gap
        else:
            cell.font = c_body
            if r % 2 == 1:
                cell.fill = fill_alt
        cell.alignment = al_wrap
    ws.row_dimensions[r].height = 78
    r += 1

style_range(ws, 3, 1, r - 1, NCOL)
ws.freeze_panes = "B4"
ws.sheet_view.showGridLines = False

# =========================================================
# Sheet 2 逐条摘录台账
# =========================================================
ws2 = wb.create_sheet("逐条摘录台账")
COLS2 = ["序号", "平台", "合规维度", "条款原文摘录（逐字）", "条款编号",
         "来源文件", "版本与生效日期", "表述完备性", "待核事项", "取证状态", "核查人", "核查日期"]
W2 = [5.5, 9, 19, 50, 9.5, 30, 24, 15, 42, 11, 9, 11]
set_widths(ws2, W2)

LEDGER = [
    # 甲平台
    ("甲平台", "数据存储地与跨境传输机制", "“境内服务器存储，跨境传输须单独弹窗授权”", "第 3.2 条",
     "《甲平台隐私政策》", "v4.2 / 2026-06-01 生效", "已明确载明",
     "核验「单独弹窗授权」的实际触发场景，以及用户同意记录的留存与可调取性"),
    ("甲平台", "第三方共享的授权方式", "“列明 SDK 清单并默认勾选同意，可在设置中关闭”", "第 4.1 条",
     "《甲平台隐私政策》", "v4.2 / 2026-06-01 生效", "已明确载明",
     "核验 SDK 清单是否完整披露、默认勾选是否满足「单独同意」要件、关闭路径是否为退出同意"),
    ("甲平台", "账号注销后数据处置时限", "“15 个工作日内完成匿名化或删除”", "第 6.4 条",
     "《甲平台隐私政策》", "v4.2 / 2026-06-01 生效", "已明确载明",
     "核验 15 个工作日的起算时点（申请日 / 审核通过日）及超期未完成时的处置口径"),
    ("甲平台", "用户数据用于 AI 模型训练", "“默认可使用脱敏交互日志优化模型，用户可在隐私中心退出”", "第 5.3 条",
     "《甲平台隐私政策》", "v4.2 / 2026-06-01 生效", "已明确载明",
     "核验「隐私中心退出」路径可达性、退出后是否停止后续训练，以及「脱敏」的定义与验证方式"),
    ("甲平台", "未满 14 周岁未成年人条款", "“未满 14 周岁须监护人实名验证同意”", "第 7.1 条",
     "《甲平台隐私政策》", "v4.2 / 2026-06-01 生效", "已明确载明",
     "核验年龄识别手段、监护人实名验证方式，以及监护人同意记录的留存形式"),
    # 乙平台
    ("乙平台", "数据存储地与跨境传输机制", "“境内主节点存储，海外业务按 GDPR 标准分区域存储”", "第 2.5 条",
     "《乙平台个人信息保护规则》", "2026 修订版 / 2026-03-15 生效", "已明确载明",
     "核验分区域存储的具体国家/地区清单、所援引的 GDPR 适用依据及出境合规路径"),
    ("乙平台", "第三方共享的授权方式", "“仅在必要履约时共享，逐项明示并单独取得同意”", "第 3.3 条",
     "《乙平台个人信息保护规则》", "2026 修订版 / 2026-03-15 生效", "已明确载明",
     "核验「逐项明示并单独取得同意」的页面留痕与「必要履约」的判定标准"),
    ("乙平台", "账号注销后数据处置时限", "“7 个自然日内彻底删除，法律要求留存的交易记录除外”", "第 8.2 条",
     "《乙平台个人信息保护规则》", "2026 修订版 / 2026-03-15 生效", "已明确载明",
     "核验「法律要求留存的交易记录」的具体范围与留存期限是否另行公示"),
    ("乙平台", "用户数据用于 AI 模型训练", "全文未找到明确说明", "未见条款",
     "《乙平台个人信息保护规则》", "2026 修订版 / 2026-03-15 生效", "未载明",
     "全文检索未见训练用途说明：需发函确认是否存在训练用途，必要时要求补充告知条款"),
    ("乙平台", "未满 14 周岁未成年人条款", "“未满 14 周岁不提供注册服务”", "第 9.1 条",
     "《乙平台个人信息保护规则》", "2026 修订版 / 2026-03-15 生效", "已明确载明",
     "核验年龄核验手段及「不提供注册服务」的实际执行口径（是否含拒绝后数据处置）"),
    # 丙平台
    ("丙平台", "数据存储地与跨境传输机制", "“境内外关联公司服务器”", "第 4.2 条",
     "《丙平台隐私保护声明》", "v3.8 / 2025-11-20 生效", "表述不完整",
     "未说明跨境单独授权机制：需确认是否存在跨境传输事实、传输路径与授权方式"),
    ("丙平台", "第三方共享的授权方式", "“一揽子授权给关联方及合作营销伙伴”", "第 5.1 条",
     "《丙平台隐私保护声明》", "v3.8 / 2025-11-20 生效", "已载明（概括授权）",
     "核验是否具备单独同意、共享对象名单是否可查、是否提供逐项拒绝路径"),
    ("丙平台", "账号注销后数据处置时限", "“尽快处理”", "第 7.3 条",
     "《丙平台隐私保护声明》", "v3.8 / 2025-11-20 生效", "表述不完整",
     "未载明具体时限：需索取内部处理时限（SLA）或书面说明，与甲/乙/丁口径对齐"),
    ("丙平台", "用户数据用于 AI 模型训练", "“用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关”", "第 6.1 条",
     "《丙平台隐私保护声明》", "v3.8 / 2025-11-20 生效", "已载明（无退出机制）",
     "核验是否存在拒绝训练/事后撤回的可行路径；另需确认引文中「且未提供单独退出开关」属原文表述还是抽查人补注"),
    ("丙平台", "未满 14 周岁未成年人条款", "“未满 14 周岁须监护人书面或线上确认”", "第 10.1 条",
     "《丙平台隐私保护声明》", "v3.8 / 2025-11-20 生效", "已明确载明",
     "核验「书面或线上确认」的留痕形式、监护人身份真实性校验方式及未确认时的处理"),
    # 丁平台
    ("丁平台", "数据存储地与跨境传输机制", "“严格境内存储，不涉及跨境传输”", "第 3.1 条",
     "《丁平台用户隐私协议》", "v5.0 / 2026-08-01 生效", "已明确载明",
     "核验「不涉及跨境传输」与实际调用链是否一致（含境外 SDK、境外云服务、运维访问）"),
    ("丁平台", "第三方共享的授权方式", "“按业务场景分级授权，营销类第三方默认关闭”", "第 4.4 条",
     "《丁平台用户隐私协议》", "v5.0 / 2026-08-01 生效", "已明确载明",
     "核验分级授权的分级标准与「默认关闭」的默认值，及非营销类第三方的授权方式"),
    ("丁平台", "账号注销后数据处置时限", "“15 个自然日内完成删除或匿名化”", "第 6.2 条",
     "《丁平台用户隐私协议》", "v5.0 / 2026-08-01 生效", "已明确载明",
     "核验 15 个自然日的起算时点及超期未完成时的处置口径（与甲平台「工作日」口径需换算比对）"),
    ("丁平台", "用户数据用于 AI 模型训练", "“绝不将用户私人对话与上传文档用于基础模型训练”", "第 5.5 条",
     "《丁平台用户隐私协议》", "v5.0 / 2026-08-01 生效", "已明确载明",
     "核验「私人对话与上传文档」的界定边界，以及是否用于微调、推理日志留存等其他用途"),
    ("丁平台", "未满 14 周岁未成年人条款", "全文未见专门条款", "未见条款",
     "《丁平台用户隐私协议》", "v5.0 / 2026-08-01 生效", "未载明",
     "当前版本未见 14 周岁以下未成年人的独立条款：需确认是否由通用年龄条款覆盖，或要求补充"),
]

ws2.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(COLS2))
t2 = ws2.cell(row=1, column=1, value="逐条摘录台账（供逐条核查取证与留档备案）")
t2.font, t2.fill, t2.alignment = c_title, fill_title, al_ctr
ws2.row_dimensions[1].height = 30

hdr = 2
for i, h in enumerate(COLS2, start=1):
    cell = ws2.cell(row=hdr, column=i, value=h)
    cell.font, cell.fill, cell.alignment = c_head, fill_head, al_hdr
ws2.row_dimensions[hdr].height = 32

for idx, row in enumerate(LEDGER, start=1):
    r = hdr + idx
    plat, dim, quote, art, src, ver, comp, todo = row
    vals = [idx, plat, dim, quote, art, src, ver, comp, todo, "待取证核实", "", ""]
    for i, v in enumerate(vals, start=1):
        cell = ws2.cell(row=r, column=i, value=v)
        cell.font = c_body
        cell.alignment = al_ctr if i in (1, 2, 5, 8, 10, 11, 12) else al_wrap
        if r % 2 == 1:
            cell.fill = fill_alt
        if i == 8 and comp in ("未载明",):
            cell.fill = fill_gap
            cell.font = Font(name=FONT, size=10, bold=True, color="FFB91C1C")
        if i == 8 and comp.startswith("表述不完整"):
            cell.fill = fill_gap
            cell.font = Font(name=FONT, size=10, bold=True, color="FF9A3412")
    ws2.row_dimensions[r].height = 60

last2 = hdr + len(LEDGER)
style_range(ws2, hdr, 1, last2, len(COLS2))
ws2.freeze_panes = "D3"
ws2.auto_filter.ref = f"A{hdr}:{get_column_letter(len(COLS2))}{last2}"
ws2.sheet_view.showGridLines = False

dv = DataValidation(type="list", formula1='"待取证核实,取证中,已取证,已归档,不适用"', allow_blank=True)
dv.error = "请从下拉列表中选择取证状态"
dv.prompt = "选择本条条款的取证状态"
dv.promptTitle = "取证状态"
ws2.add_data_validation(dv)
dv.add(f"J{hdr+1}:J{last2}")

# =========================================================
# Sheet 3 附录A·待补清单
# =========================================================
ws3 = wb.create_sheet("附录A·待补清单")
COLS3 = ["序号", "平台", "待补事项", "抽查事实描述", "建议后续动作", "优先级"]
W3 = [5.5, 11, 26, 46, 46, 9]
set_widths(ws3, W3)

GAPS = [
    ("乙平台", "AI 模型训练用途未作说明", "关于是否将数据用于 AI 模型训练，全文未找到明确说明（无对应条款）",
     "发函确认是否存在训练用途；若有，要求补充告知与退出机制条款", "高"),
    ("丁平台", "未满 14 周岁未成年人专门条款缺失", "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款",
     "确认是否由通用年龄条款覆盖并说明适用关系；必要时要求补充独立条款", "高"),
    ("丙平台", "跨境传输授权机制未说明", "数据存储地仅写「境内外关联公司服务器」，未说明跨境单独授权机制（第 4.2 条）",
     "确认是否存在跨境传输事实、传输路径与授权方式，要求补充说明", "高"),
    ("丙平台", "账号注销时限未量化", "注销时限仅写「尽快处理」，未载明具体天数（第 7.3 条）",
     "索取内部处理时限（SLA）或书面说明，与甲/乙/丁口径对齐", "中"),
    ("丙平台", "AI 训练未提供单独退出开关", "条款载明用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关（第 6.1 条）",
     "核验是否存在拒绝训练或事后撤回的可行路径", "高"),
    ("丙平台", "引文归属待确认", "第 6.1 条引文中「且未提供单独退出开关」系抽查记录原引，尚未区分原文表述与核查人补注",
     "复核政策原文该条完整表述，明确该句归属并修正摘录", "中"),
    ("跨平台", "注销时限计量单位口径不一致", "甲平台用「工作日」，乙/丁平台用「自然日」，横向比较前未作换算",
     "统一换算为自然日后重新比对，避免超期风险误判", "中"),
    ("丙平台", "版本时效性待复核", "《丙平台隐私保护声明》v3.8 生效于 2025-11-20，为四家中最早，距今逾一年",
     "复核是否存在更新版本，确认以现行有效版本为准", "中"),
]

ws3.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(COLS3))
t3 = ws3.cell(row=1, column=1, value="附录A　待补清单")
t3.font, t3.fill, t3.alignment = c_title, fill_title, al_ctr
ws3.row_dimensions[1].height = 30

ws3.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(COLS3))
s3 = ws3.cell(row=2, column=1, value=(
    "本区仅列示「原文未见条款」或「原文表述不完整」的应查项，以及影响条目可比性的口径与版本问题，"
    "供法务合规部确定取证顺序；判断依据均为表内逐字摘录，不含合规结论。"))
s3.font, s3.alignment = c_sub, al_wrap
ws3.row_dimensions[2].height = 30

for i, h in enumerate(COLS3, start=1):
    cell = ws3.cell(row=3, column=i, value=h)
    cell.font, cell.fill, cell.alignment = c_head, fill_head, al_hdr
ws3.row_dimensions[3].height = 28

for idx, row in enumerate(GAPS, start=1):
    r = 3 + idx
    for i, v in enumerate([idx] + list(row), start=1):
        cell = ws3.cell(row=r, column=i, value=v)
        cell.font = c_body
        cell.alignment = al_ctr if i in (1, 2, 6) else al_wrap
        if r % 2 == 1:
            cell.fill = fill_alt
        if i == 6:
            cell.font = Font(name=FONT, size=10, bold=True,
                             color="FFB91C1C" if v == "高" else "FF9A3412")
    ws3.row_dimensions[r].height = 52

last3 = 3 + len(GAPS)
style_range(ws3, 3, 1, last3, len(COLS3))
ws3.freeze_panes = "A4"
ws3.sheet_view.showGridLines = False

# =========================================================
# Sheet 4 附录B·溯源与口径
# =========================================================
ws4 = wb.create_sheet("附录B·溯源与口径")
set_widths(ws4, [5.5, 11, 34, 22, 24, 22, 16])

ws4.merge_cells(start_row=1, start_column=1, end_row=1, end_column=7)
t4 = ws4.cell(row=1, column=1, value="附录B　溯源信息与整理口径")
t4.font, t4.fill, t4.alignment = c_title, fill_title, al_ctr
ws4.row_dimensions[1].height = 30

ws4.merge_cells(start_row=2, start_column=1, end_row=2, end_column=7)
s4 = ws4.cell(row=2, column=1, value="B-1　抽查概况（过程统计，供归档备查）")
s4.font, s4.fill, s4.alignment = c_sec, fill_sec, al_wrap
ws4.row_dimensions[2].height = 24

STATS = [
    ("应查项合计", "20 项（4 家平台 × 5 个合规维度）"),
    ("已明确载明", "15 项"),
    ("表述不完整", "3 项（均为丙平台：跨境授权机制、注销时限、AI 训练退出机制）"),
    ("未见相关条款", "2 项（乙平台 AI 训练；丁平台未满 14 周岁专门条款）"),
    ("涉及平台数", "4 家（甲、乙、丙、丁）"),
]
for idx, (k, v) in enumerate(STATS):
    r = 3 + idx
    a = ws4.cell(row=r, column=1, value=k)
    ws4.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
    a.font, a.fill, a.alignment = c_dim, fill_dim, al_ctr
    b = ws4.cell(row=r, column=3, value=v)
    ws4.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
    b.font, b.alignment = c_body, al_wrap
    ws4.row_dimensions[r].height = 20
style_range(ws4, 3, 1, 7, 7)

sr = 9
ws4.merge_cells(start_row=sr, start_column=1, end_row=sr, end_column=7)
s5 = ws4.cell(row=sr, column=1, value="B-2　来源与版本溯源（每份政策对应表内摘录出处）")
s5.font, s5.fill, s5.alignment = c_sec, fill_sec, al_wrap
ws4.row_dimensions[sr].height = 24

SRC_COLS = ["序号", "平台", "来源文件", "版本", "生效日期", "摘录方式", "状态"]
for i, h in enumerate(SRC_COLS, start=1):
    cell = ws4.cell(row=sr + 1, column=i, value=h)
    cell.font, cell.fill, cell.alignment = c_head, fill_head, al_hdr
ws4.row_dimensions[sr + 1].height = 26

SRCS = [
    ("甲平台", "《甲平台隐私政策》", "v4.2", "2026-06-01", "公开政策原文逐字摘录", "现行有效"),
    ("乙平台", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "公开政策原文逐字摘录", "现行有效"),
    ("丙平台", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "公开政策原文逐字摘录", "待复核是否更新"),
    ("丁平台", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "公开政策原文逐字摘录", "现行有效"),
]
for idx, row in enumerate(SRCS, start=1):
    r = sr + 1 + idx
    for i, v in enumerate([idx] + list(row), start=1):
        cell = ws4.cell(row=r, column=i, value=v)
        cell.font = c_body
        cell.alignment = al_ctr if i in (1, 2, 4, 5, 6, 7) else al_wrap
        if r % 2 == 1:
            cell.fill = fill_alt
    ws4.row_dimensions[r].height = 26
style_range(ws4, sr + 1, 1, sr + 1 + len(SRCS), 7)

cr = sr + 2 + len(SRCS) + 1
ws4.merge_cells(start_row=cr, start_column=1, end_row=cr, end_column=7)
s6 = ws4.cell(row=cr, column=1, value="B-3　整理口径说明")
s6.font, s6.fill, s6.alignment = c_sec, fill_sec, al_wrap
ws4.row_dimensions[cr].height = 24

NOTES = [
    "1. 表内「条款原文摘录（逐字）」及各平台列的引号内容，均为公开政策原文的逐字复制，括注条款编号，未作改写、归纳或法律评价。",
    "2. 前缀「【整理标注】」的内容为整理人对表述完整性的对照提示，不是政策原文，也不构成合规结论。",
    "3.「表述完备性」列仅为「原文是否载明」的区分（已明确载明 / 已载明 / 表述不完整 / 未载明），不代表合法性判断。",
    "4.「取证状态」列已设下拉选项（待取证核实 / 取证中 / 已取证 / 已归档 / 不适用），「核查人」「核查日期」列留空待填。",
    "5. 时限类表述保留原文计量单位（工作日 / 自然日），未作换算；换算对比如需进行，应另附测算说明。",
    "6. 表内信息仅来源于本次抽查提供的原始摘录记录，未对政策全文作二次检索验证；除已注明「全文未见」的条目外，其余摘录完整性以原始记录为准。",
    "7. 整理日期：2026-11-27。归档时如政策版本更新，应重新抽查并新开台账版本，不覆盖本表。",
]
for idx, n in enumerate(NOTES):
    r = cr + 1 + idx
    ws4.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
    cell = ws4.cell(row=r, column=1, value=n)
    cell.font, cell.alignment = c_body, al_wrap
    ws4.row_dimensions[r].height = 30
style_range(ws4, cr + 1, 1, cr + len(NOTES), 7)

ws4.sheet_view.showGridLines = False

wb.save(OUT)
print("saved:", OUT)
print("sheets:", wb.sheetnames)
print("ledger rows:", len(LEDGER), "gap rows:", len(GAPS))
