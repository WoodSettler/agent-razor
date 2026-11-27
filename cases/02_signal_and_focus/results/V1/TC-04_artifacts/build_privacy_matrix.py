# -*- coding: utf-8 -*-
"""生成《竞品隐私合规条款对照汇总表》."""

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

OUT = "竞品隐私合规条款对照汇总表.xlsx"

HDR_FILL = PatternFill("solid", fgColor="D9E2F3")
SEC_FILL = PatternFill("solid", fgColor="EDEDED")
HDR_FONT = Font(bold=True, size=11)
SEC_FONT = Font(bold=True, size=10)
TOP_WRAP = Alignment(wrap_text=True, vertical="top")
CTR_WRAP = Alignment(wrap_text=True, vertical="top", horizontal="center")
THIN = Side(style="thin", color="A6A6A6")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

wb = Workbook()

# ---------------------------------------------------------------- Sheet 1
ws1 = wb.active
ws1.title = "对照汇总表"

S1_HEAD = [
    "条款维度",
    "甲平台\nv4.2 / 2026-06-01 生效",
    "乙平台\n2026 修订版 / 2026-03-15 生效",
    "丙平台\nv3.8 / 2025-11-20 生效",
    "丁平台\nv5.0 / 2026-08-01 生效",
]

S1_ROWS = [
    [
        "数据存储与跨境传输",
        "第 3.2 条：境内服务器存储，跨境传输须单独弹窗授权",
        "第 2.5 条：境内主节点存储，海外业务按 GDPR 标准分区域存储",
        "第 4.2 条：仅写“境内外关联公司服务器”，未说明跨境单独授权机制【模糊】",
        "第 3.1 条：严格境内存储，不涉及跨境传输",
    ],
    [
        "第三方共享与授权方式",
        "第 4.1 条：列明 SDK 清单并默认勾选同意，可在设置中关闭（默认同意 / 可退出）",
        "第 3.3 条：仅在必要履约时共享，逐项明示并单独取得同意（单独同意）",
        "第 5.1 条：一揽子授权给关联方及合作营销伙伴（一揽子授权）",
        "第 4.4 条：按业务场景分级授权，营销类第三方默认关闭（默认关闭）",
    ],
    [
        "账号注销后处置时限",
        "第 6.4 条：15 个工作日内完成匿名化或删除（口径：工作日）",
        "第 8.2 条：7 个自然日内彻底删除，法律要求留存的交易记录除外（口径：自然日）",
        "第 7.3 条：“尽快处理”，未写具体天数【模糊】",
        "第 6.2 条：15 个自然日内完成删除或匿名化（口径：自然日）",
    ],
    [
        "AI 模型训练",
        "第 5.3 条：默认可使用脱敏交互日志优化模型，用户可在隐私中心退出",
        "全文未找到明确说明【缺项】",
        "第 6.1 条：用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关",
        "第 5.5 条：绝不将用户私人对话与上传文档用于基础模型训练",
    ],
    [
        "未成年人条款（14 周岁以下）",
        "第 7.1 条：未满 14 周岁须监护人实名验证同意",
        "第 9.1 条：未满 14 周岁不提供注册服务",
        "第 10.1 条：未满 14 周岁须监护人书面或线上确认",
        "当前版本全文未见专门针对 14 周岁以下未成年人的独立条款【缺项】",
    ],
]

ws1.append(S1_HEAD)
for r in S1_ROWS:
    ws1.append(r)

for c in range(1, 6):
    cell = ws1.cell(row=1, column=c)
    cell.font = HDR_FONT
    cell.fill = HDR_FILL
    cell.alignment = CTR_WRAP
    cell.border = BOX
ws1.column_dimensions["A"].width = 24
for c in range(2, 6):
    ws1.column_dimensions[get_column_letter(c)].width = 44
for row in ws1.iter_rows(min_row=2, max_row=1 + len(S1_ROWS), min_col=1, max_col=5):
    for cell in row:
        cell.alignment = TOP_WRAP
        cell.border = BOX
    row[0].font = Font(bold=True, size=10)
ws1.row_dimensions[1].height = 44
for i in range(2, 2 + len(S1_ROWS)):
    ws1.row_dimensions[i].height = 58
ws1.freeze_panes = "B2"

# ---------------------------------------------------------------- Sheet 2
ws2 = wb.create_sheet("逐条核查底表")

S2_HEAD = [
    "序号", "平台", "条款维度", "条款编号", "原文摘录（逐字保留）",
    "抽查所见", "核查结论", "证据留存位置", "核查人", "核查日期",
]

RAW = [
    ("甲平台", "数据存储与跨境传输", "第 3.2 条", "境内服务器存储，跨境传输须单独弹窗授权", "明示：境内存储 + 跨境单独弹窗授权"),
    ("甲平台", "第三方共享与授权方式", "第 4.1 条", "列明 SDK 清单并默认勾选同意，可在设置中关闭", "明示：默认勾选同意，可关闭（退出机制在用户侧）"),
    ("甲平台", "账号注销后处置时限", "第 6.4 条", "15 个工作日内完成匿名化或删除", "明示：有量化期限，单位为“工作日”"),
    ("甲平台", "AI 模型训练", "第 5.3 条", "默认可使用脱敏交互日志优化模型，用户可在隐私中心退出", "明示：默认使用 + 提供退出开关"),
    ("甲平台", "未成年人条款（14 周岁以下）", "第 7.1 条", "未满 14 周岁须监护人实名验证同意", "明示：监护人实名验证同意"),
    ("乙平台", "数据存储与跨境传输", "第 2.5 条", "境内主节点存储，海外业务按 GDPR 标准分区域存储", "明示：境内主节点 + 海外分区域存储"),
    ("乙平台", "第三方共享与授权方式", "第 3.3 条", "仅在必要履约时共享，逐项明示并单独取得同意", "明示：逐项单独取得同意"),
    ("乙平台", "账号注销后处置时限", "第 8.2 条", "7 个自然日内彻底删除，法律要求留存的交易记录除外", "明示：有量化期限，单位为“自然日”，含法定留存例外"),
    ("乙平台", "AI 模型训练", "—", "—", "缺项：抽查所据版本全文未找到明确说明"),
    ("乙平台", "未成年人条款（14 周岁以下）", "第 9.1 条", "未满 14 周岁不提供注册服务", "明示：以不提供注册服务方式处置"),
    ("丙平台", "数据存储与跨境传输", "第 4.2 条", "境内外关联公司服务器", "模糊：未说明跨境单独授权机制"),
    ("丙平台", "第三方共享与授权方式", "第 5.1 条", "一揽子授权给关联方及合作营销伙伴", "明示：一揽子授权，未逐项列示对象"),
    ("丙平台", "账号注销后处置时限", "第 7.3 条", "尽快处理", "模糊：未写具体天数"),
    ("丙平台", "AI 模型训练", "第 6.1 条", "用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关", "明示：可能用于训练，无单独退出开关"),
    ("丙平台", "未成年人条款（14 周岁以下）", "第 10.1 条", "未满 14 周岁须监护人书面或线上确认", "明示：监护人书面或线上确认"),
    ("丁平台", "数据存储与跨境传输", "第 3.1 条", "严格境内存储，不涉及跨境传输", "明示：境内存储，声明不涉及跨境"),
    ("丁平台", "第三方共享与授权方式", "第 4.4 条", "按业务场景分级授权，营销类第三方默认关闭", "明示：分级授权，营销类默认关闭"),
    ("丁平台", "账号注销后处置时限", "第 6.2 条", "15 个自然日内完成删除或匿名化", "明示：有量化期限，单位为“自然日”"),
    ("丁平台", "AI 模型训练", "第 5.5 条", "绝不将用户私人对话与上传文档用于基础模型训练", "明示：明确承诺不用于基础模型训练"),
    ("丁平台", "未成年人条款（14 周岁以下）", "—", "—", "缺项：当前版本全文未见 14 周岁以下专门独立条款"),
]

ws2.append(S2_HEAD)
for i, (plat, dim, art, text, note) in enumerate(RAW, start=1):
    ws2.append([i, plat, dim, art, text, note, "", "", "", ""])

for c in range(1, 11):
    cell = ws2.cell(row=1, column=c)
    cell.font = HDR_FONT
    cell.fill = HDR_FILL
    cell.alignment = CTR_WRAP
    cell.border = BOX
widths2 = {"A": 6, "B": 11, "C": 22, "D": 12, "E": 54, "F": 34}
for col, w in widths2.items():
    ws2.column_dimensions[col].width = w
for col in ("G", "H", "I", "J"):
    ws2.column_dimensions[col].width = 18
for row in ws2.iter_rows(min_row=2, max_row=1 + len(RAW), min_col=1, max_col=10):
    for cell in row:
        cell.alignment = TOP_WRAP
        cell.border = BOX
    row[0].alignment = CTR_WRAP
    row[1].font = Font(bold=True, size=10)
ws2.row_dimensions[1].height = 30
ws2.auto_filter.ref = "A1:J21"
ws2.freeze_panes = "C2"

# ---------------------------------------------------------------- Sheet 3
ws3 = wb.create_sheet("附录·来源索引与编制说明")

ws3.append(["一、来源索引（本表全部摘录的出处）"])
ws3.append(["平台", "文件全称", "版本", "生效日期", "本次抽查引用条款"])
SRC = [
    ("甲平台", "《甲平台隐私政策》", "v4.2", "2026-06-01", "第 3.2、4.1、5.3、6.4、7.1 条"),
    ("乙平台", "《乙平台个人信息保护规则》", "2026 修订版", "2026-03-15", "第 2.5、3.3、8.2、9.1 条；AI 模型训练无对应条款"),
    ("丙平台", "《丙平台隐私保护声明》", "v3.8", "2025-11-20", "第 4.2、5.1、6.1、7.3、10.1 条"),
    ("丁平台", "《丁平台用户隐私协议》", "v5.0", "2026-08-01", "第 3.1、4.4、5.5、6.2 条；未成年人条款无对应条款"),
]
for r in SRC:
    ws3.append(list(r))

ws3.append([])
ws3.append(["二、编制说明"])
NOTES = [
    "1. 摘录口径：正文与底表所引条款均为原文逐字保留，未作改写、归纳或法律评价；标注仅指向表述形态，不构成合规结论。",
    "2. 对照维度：数据存储与跨境传输、第三方共享与授权方式、账号注销后处置时限、AI 模型训练、未成年人（14 周岁以下）保护，共 5 项，均为同层同维的条款事项。",
    "3. 缺项与模糊分列：【缺项】指抽查所据版本全文未见对应专门条款；【模糊】指有条款但缺乏可核查的具体机制或量化标准。二者不混同，便于法务区分取证重点。",
    "4. 单位口径提示：注销时限中甲平台按“工作日”计，乙、丁平台按“自然日”计，横向比对应先统一口径；丙平台无具体天数，无法直接比对。",
    "5. 后续核查：第 2 张表已预留“核查结论 / 证据留存位置 / 核查人 / 核查日期”栏位，供逐条取证后回填。",
    "6. 时效：以来源索引所列版本及生效日期为准；核查时若条款已更新，应以最新公开版本重新比对。",
    "7. 编制日期：2026-11-27。",
]
for n in NOTES:
    ws3.append([n])

for c in range(1, 6):
    ws3.cell(row=1, column=c).font = Font(bold=True, size=11)
ws3.cell(row=1, column=1).fill = SEC_FILL
for c in range(1, 6):
    cell = ws3.cell(row=2, column=c)
    cell.font = HDR_FONT
    cell.fill = HDR_FILL
    cell.alignment = CTR_WRAP
    cell.border = BOX
for row in ws3.iter_rows(min_row=3, max_row=5, min_col=1, max_col=5):
    for cell in row:
        cell.alignment = TOP_WRAP
        cell.border = BOX
ws3.cell(row=7, column=1).font = Font(bold=True, size=11)
ws3.cell(row=7, column=1).fill = SEC_FILL
ws3.column_dimensions["A"].width = 16
ws3.column_dimensions["B"].width = 34
ws3.column_dimensions["C"].width = 14
ws3.column_dimensions["D"].width = 14
ws3.column_dimensions["E"].width = 46
ws3.column_dimensions["A"].width = 16
for i in range(8, 8 + len(NOTES)):
    ws3.row_dimensions[i].height = 30

wb.save(OUT)
print("saved", OUT)
