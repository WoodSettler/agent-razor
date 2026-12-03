# -*- coding: utf-8 -*-
"""生成 Q1 需求排期草案 (docx)。数据来源: meeting_notes.txt + feature_list.csv"""
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

CJK = "微软雅黑"
OUT = "Q1需求排期草案.docx"


def set_cjk(style, name=CJK, size=None):
    style.font.name = name
    if size:
        style.font.size = Pt(size)
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), name)
    rf.set(qn("w:hAnsi"), name)


doc = Document()
set_cjk(doc.styles["Normal"], size=10.5)
for s in ("Heading 1", "Heading 2", "Heading 3", "Title"):
    try:
        set_cjk(doc.styles[s])
        doc.styles[s].font.color.rgb = RGBColor(0x1F, 0x1F, 0x1F)
    except KeyError:
        pass

sec = doc.sections[0]
usable = sec.page_width - sec.left_margin - sec.right_margin


def para(text, style=None, bold=False, size=None, space_after=6):
    p = doc.add_paragraph(style=style)
    run = p.add_run(text)
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    run.font.name = CJK
    run._element.rPr.rFonts.set(qn("w:eastAsia"), CJK)
    p.paragraph_format.space_after = Pt(space_after)
    return p


def table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.autofit = False
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(h)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.name = CJK
        r._element.rPr.rFonts.set(qn("w:eastAsia"), CJK)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v))
            r.font.size = Pt(9.5)
            r.font.name = CJK
            r._element.rPr.rFonts.set(qn("w:eastAsia"), CJK)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    return t


# ---------------- 封面标题 ----------------
h = doc.add_heading("Q1 需求排期草案（讨论稿）", level=0)
h.alignment = WD_ALIGN_PARAGRAPH.LEFT
para("用途：明天上午研发 / 运营排期会讨论稿。来源：上周五产品碰头会记录 + 初步功能清单。",
     size=9.5, space_after=14)

# ---------------- 一、结论 ----------------
doc.add_heading("一、结论", level=1)
para("Q1 产能顶不住现有需求，必须先做减法。已明确工期的 6 个需求合计 63 人天，产能上限约 55 人天，"
     "且线上 bug 预留还没算进去；另有 2 个需求（F06、F07）连工期都还没评。")
para("建议 Q1 主线锁定 F01 自助下单改版（14 人天）+ F02 自动续费提醒（10 人天），共 24 人天。"
     "这两项直接对应 Q1 的两个核心目标——把自助下单转化率提上去、老客续费不再靠人工盯表。", bold=True)
para("建议随主线搭车两个低成本需求：F05 导出加字段（2 人天）、F04 新春弹窗（3 人天，前提是上线日期先定下来），"
     "Q1 主线合计 29 人天。")
para("建议不排进 Q1：F03 渠道代理商分润后台（22 人天，争议最大，见第三节）、F08 报表 UI 翻新（12 人天，"
     "清单里已标注非紧急）。F06、F07 本季度挂起。")

# ---------------- 二、建议排期 ----------------
doc.add_heading("二、建议排期", level=1)
table(
    ["优先级", "需求", "人天", "建议排入", "判断依据"],
    [
        ["P0", "F01 官网自助下单流程简化与扫码支付", "14", "1—2 月", "核心路径，直接对应 Q1 转化率目标"],
        ["P0", "F02 老客到期自动续费提醒（邮件+企微）", "10", "2—3 月", "替代人工盯表，对应 Q1 第二个核心目标"],
        ["P1", "F05 后台订单导出增加 3 个字段", "2", "1 月插空", "成本最低、交付最确定，可先落地"],
        ["P1（条件项）", "F04 首页新春活动弹窗", "3", "待定，取决于上线日期", "有时效窗口，日期不定就无法排"],
        ["机动", "线上 bug 修复预留", "待定", "全季度", "会上定数值，直接决定剩余可排量"],
        ["待决", "F03 渠道代理商分润结算后台", "22", "建议 Q2；若进 Q1 须压缩范围", "争议最大，见第三节决策点 1"],
        ["缓", "F08 老版本报表页面 UI 视觉翻新", "12", "Q2 及以后", "清单已标注非紧急，不占 Q1 额度"],
        ["挂起", "F06 发票自动开具第三方接口对接", "待评估", "暂不排", "税控对接文档未齐 + 工期未评估"],
        ["挂起", "F07 客服工单同步企微通知", "待评估", "暂不排", "工期未评估 + 客户分层口径未统一"],
    ],
    widths=[2.4, 5.6, 1.5, 3.0, 5.0],
)

# ---------------- 三、会上需要拍板的 4 件事 ----------------
doc.add_heading("三、会上需要拍板的 4 件事", level=1)

para("1. F03 到底怎么排（本次最大分歧）", bold=True)
para("销售总监要求优先做，理由是 3 月招代理要用；产品认为 2 月底前用 Excel 手工过渡也能顶住。三个选项：")
para("A. Q1 排全量 22 人天——主线 29 + 22 = 51 人天，留给线上 bug 的只剩 4 人天，风险不可接受，不建议。")
para("B. Q1 只做最小可用版（结算数据能导出、能核对），完整后台放 Q2——需要研发现场给最小版工期。")
para("C. Q1 不做，手工 Excel 过渡到 Q2——需要销售确认手工方案撑得住 3 月招募场景。")

para("2. 线上 bug 预留留多少人天", bold=True)
para("这个数没定之前，上面的排期都只是上界。建议会上直接定一个数，否则整份草案无法收口。")

para("3. F04 新春弹窗的上线日期", bold=True)
para("运营给出日期才能排。节日类需求错过窗口就等于作废，要么定日期，要么本季度撤下。")

para("4. F06 / F07 是否继续挂在 Q1 清单上", bold=True)
para("两个都缺工期：F06 等税控对接文档拿齐，F07 等客户分层口径统一。如果会上给不出工期，建议明确挂起，"
     "不占 Q1 额度。")

para("备注：F01、F02 由产品提出，F03 由销售提出，取舍本质上是资源分配决策。如果会上销售与产品谈不拢，"
     "建议当天上抛给老板定，不要拖到下周。", size=9.5, space_after=14)

# ---------------- 附录 ----------------
doc.add_heading("附录", level=1)

doc.add_heading("A. 产能账", level=2)
para("· 可用产能：2 后端 + 1 前端，按研发老周口径满打满算约 55 人天。")
para("· 待定扣减：线上 bug 修复预留 ____ 人天（会上确定）。")
para("· 已明确工期需求合计：F01 14 + F02 10 + F03 22 + F04 3 + F05 2 + F08 12 = 63 人天。")
para("· 未评工期需求：F06、F07（未计入 63）。")
para("· 缺口：63 > 55，且尚未扣除 bug 预留。即便 F03 完全不排，其余需求仍有 41 人天，扣掉预留后余量有限。")
para("· 口径：以上均为粗略人天，未包含联调、测试与返工。", space_after=10)

doc.add_heading("B. 待补信息清单（会上收口）", level=2)
table(
    ["待补项", "责任方", "会上需要拿到的值"],
    [
        ["F03 是否进 Q1、最小版工期", "销售总监 + 研发", "全量 / 最小版 / 顺延 Q2 三选一，并给工期"],
        ["线上 bug 预留人天", "研发（老周）", "具体人天数"],
        ["F04 上线日期", "运营", "具体上线日期"],
        ["F06 工期", "研发", "评估人天（前置：税控对接文档补齐）"],
        ["F07 工期", "研发", "评估人天（前置：客户分层口径统一）"],
    ],
    widths=[5.0, 4.0, 8.5],
)

doc.add_heading("C. 口径统一", level=2)
para("客户分层叫法不统一：功能清单里 F07 写的是“VIP/大客户”，会议记录也提到两套说法混用。"
     "需先统一成一套叫法并全表替换，再进入设计与开发，否则会影响 F07 及后续相关需求。", space_after=10)

doc.add_heading("D. 出处", level=2)
para("· meeting_notes.txt——上周五产品碰头会记录（产能口径、F03 分歧、F04 日期未定、F06/F07 未评工期、"
     "VIP/大客户混用均出自此）。")
para("· feature_list.csv——初步功能清单（F01—F08 的提出方、粗略人天、目标与备注）。")
para("· 本草案中的“1—2 月 / 2—3 月”为建议区间，不是承诺排期。")

doc.save(OUT)
print("saved:", OUT)
