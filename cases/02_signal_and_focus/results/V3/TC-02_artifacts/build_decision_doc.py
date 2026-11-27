# -*- coding: utf-8 -*-
"""生成《智能客服系统建设路径决策建议》汇报文档（结论驱动版）。"""

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HEAD_FONT = "微软雅黑"
BODY_FONT = "微软雅黑"

NAVY = RGBColor(0x1F, 0x38, 0x64)
INK = RGBColor(0x26, 0x26, 0x26)
MUTED = RGBColor(0x7F, 0x7F, 0x7F)
RED = RGBColor(0xB0, 0x2A, 0x2A)
GREEN = RGBColor(0x1E, 0x6B, 0x3A)


def style_run(run, name=BODY_FONT, size=10.5, bold=False, color=INK, italic=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)
    return run


def shade(element, fill):
    """给段落或单元格加底色。"""
    target = element._element.get_or_add_tcPr() if hasattr(element, "_tc") else element._element.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    target.append(shd)


def para_border(paragraph, edges=("bottom",), color="1F3864", size=8, space=6):
    ppr = paragraph._element.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    for edge in edges:
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(size))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color)
        pbdr.append(el)
    ppr.append(pbdr)


def spacing(paragraph, before=0, after=6, line=1.35):
    pf = paragraph.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line


def body(doc, text, size=10.5, bold=False, color=INK, before=0, after=6, indent=0.0, align=None, line=1.4):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.left_indent = Cm(indent)
    spacing(p, before, after, line)
    style_run(p.add_run(text), size=size, bold=bold, color=color)
    return p


def heading(doc, text, first=False):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    spacing(p, 10 if not first else 4, 5, 1.2)
    style_run(p.add_run(text), name=HEAD_FONT, size=12.5, bold=True, color=NAVY)
    para_border(p, edges=("bottom",), color="D6DCE5", size=6, space=3)
    return p


def lead_para(doc, lead, rest, size=10.5, after=6):
    """加粗小标签 + 常规正文，同一段。"""
    p = doc.add_paragraph()
    spacing(p, 0, after, 1.4)
    p.paragraph_format.left_indent = Cm(0.72)
    p.paragraph_format.first_line_indent = Cm(-0.72)
    style_run(p.add_run(lead), size=size, bold=True, color=NAVY)
    style_run(p.add_run(rest), size=size, color=INK)
    return p


doc = Document()

# ---------- 页面 ----------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.1)
sec.bottom_margin = Cm(2.1)
sec.left_margin = Cm(2.4)
sec.right_margin = Cm(2.4)
CONTENT_W = 16.2

normal = doc.styles["Normal"]
normal.font.name = BODY_FONT
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

# ---------- 标题区 ----------
t = doc.add_paragraph()
spacing(t, 0, 4, 1.15)
style_run(t.add_run("智能客服系统建设路径决策建议"), name=HEAD_FONT, size=19, bold=True, color=NAVY)

meta = doc.add_paragraph()
spacing(meta, 0, 14, 1.2)
style_run(meta.add_run("呈报：分管副总裁　｜　报送：智能客服选型项目组　｜　"), size=9, color=MUTED)
style_run(meta.add_run("事由：请本周五前拍板"), size=9, bold=True, color=RED)
para_border(meta, edges=("bottom",), color="1F3864", size=10, space=8)

# ---------- 一、结论 ----------
heading(doc, "一、结论")
p = doc.add_paragraph()
spacing(p, 0, 3, 1.3)
p.paragraph_format.left_indent = Cm(0.3)
p.paragraph_format.right_indent = Cm(0.3)
style_run(
    p.add_run("建议采纳路径三：采购 B 厂商私有化部署方案 + 轻量二次开发。"),
    size=12.5, bold=True, color=NAVY,
)
p = doc.add_paragraph()
spacing(p, 0, 8, 1.3)
p.paragraph_format.left_indent = Cm(0.3)
p.paragraph_format.right_indent = Cm(0.3)
style_run(p.add_run("首年总投入 "), size=11)
style_run(p.add_run("165 万元"), size=11, bold=True, color=RED)
style_run(p.add_run("，"), size=11)
style_run(p.add_run("6 周上线"), size=11, bold=True)
style_run(p.add_run("、双十一前投产；按覆盖 75% 标准工单测算，首年净省人力支出约 "), size=11)
style_run(p.add_run("280 万元"), size=11, bold=True, color=GREEN)
style_run(p.add_run("。请本周五前拍板。"), size=11, bold=True, color=RED)
for pp in doc.paragraphs[-2:]:
    shade(pp, "F4F7FB")
    para_border(pp, edges=("left",), color="1F3864", size=18, space=8)

# 决策窗口
box = doc.add_table(rows=1, cols=1)
box.alignment = WD_TABLE_ALIGNMENT.CENTER
cell = box.cell(0, 0)
cell.width = Cm(CONTENT_W)
shade(cell, "FDF3E3")
cp = cell.paragraphs[0]
spacing(cp, 2, 2, 1.3)
style_run(cp.add_run("为什么现在必须定　"), size=9.5, bold=True, color=RGBColor(0xA8, 0x63, 0x00))
style_run(
    cp.add_run(
        "月均 12 万工单中约 75% 是高频标准问答，现全靠人工承接，年人工成本 720 万元；"
        "两个半月后即双十一高峰，现有班底接不住。决策每延后一周，都在压缩大促前的部署与压测余量。"
    ),
    size=9.5, color=INK,
)

# ---------- 二、请拍板的三项 ----------
heading(doc, "二、请拍板的三项")
lead_para(doc, "方案　", "以路径三（B 厂商私有化部署 + 轻量二次开发）作为本项目唯一建设方案，自研与开源二开不再并行推进。")
lead_para(doc, "预算　", "批准首年投入 165 万元，含软件采购与轻量二次开发。")
lead_para(doc, "授权　", "授权项目组本周内与 B 厂商进入合同谈判，并按第四部分条款锁定数据归属与迁移权益。", after=10)

# ---------- 三、为什么只剩这一条路 ----------
heading(doc, "三、为什么只剩这一条路")
body(
    doc,
    "三条候选路径不是各有长短、需要权衡，而是各自被一票否决；排除之后，B 厂商是唯一同时满足时间、合规与兜底要求的方案。",
    after=6,
)

rows = [
    ("候选路径", "决定性否决项（唯一一票）", "判定"),
    ("完全自研", "最短 9 个月才能上线", "出局：铁定赶不上双十一"),
    ("开源二次开发", "无商业级 SLA 兜底、缺成熟 NLP 运维团队", "出局：大促期间故障风险不可控"),
    ("采购 SaaS（A、C 厂商）", "仅支持公有云部署", "出局：触碰金融级隐私合规红线"),
    ("采购 SaaS（B 厂商）+ 轻量二开", "无", "通过：6 周上线、完整私有化，唯一可行解"),
]

table = doc.add_table(rows=len(rows), cols=3)
table.style = "Table Grid"
table.alignment = WD_TABLE_ALIGNMENT.CENTER
widths = (Cm(4.9), Cm(6.6), Cm(4.7))

for r, row in enumerate(rows):
    table.rows[r].allow_break_across_pages = False
    for c, text in enumerate(row):
        cell = table.cell(r, c)
        cell.width = widths[c]
        cp = cell.paragraphs[0]
        spacing(cp, 1, 1, 1.2)
        if r == 0:
            shade(cell, "1F3864")
            style_run(cp.add_run(text), size=9, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        elif r == len(rows) - 1:
            shade(cell, "E7F2EA")
            style_run(cp.add_run(text), size=9, bold=True, color=GREEN)
        else:
            if c == 0:
                style_run(cp.add_run(text), size=9, bold=True)
            elif c == 2:
                style_run(cp.add_run(text), size=9, color=RED)
            else:
                style_run(cp.add_run(text), size=9, color=MUTED)

body(
    doc,
    "B 厂商支持完整私有化部署，客户对话数据不出我方机房，满足信息安全部红线；6 周即可上线。",
    before=7, after=8,
)

# ---------- 四、唯一隐患与对策 ----------
heading(doc, "四、唯一隐患与对策")
body(doc, "唯一隐患是后期被 B 厂商单一供应商锁定。对策是在采购合同中写死以下三条，谈判不达成即不签约：", after=6)
lead_para(doc, "① 资产归属　", "全量对话数据与知识库资产归属我方。")
lead_para(doc, "② 标准导出　", "约定标准导出接口，数据与知识可随时整体导出。")
lead_para(doc, "③ 迁移协助　", "约定迁移协助义务，含切换期技术支持与知识库迁移。", after=7)
body(
    doc,
    "建议同步约定 SLA 未达标的责任条款——这正是开源方案被否决的那层兜底。",
    size=10, color=MUTED, after=10,
)

# ---------- 五、溯源与测算边界 ----------
heading(doc, "五、溯源与测算边界")
lead_para(doc, "评估产出物　", "5 家主流 SaaS 供应商调研、28 项技术与业务评估指标、3 轮跨部门 Demo 演示、6 份 POC 测试报告，另评估 2 套开源框架。")
lead_para(doc, "对应底稿　", "开源客服选型笔记_0910.md；智能客服POC打分表_v2.xlsx；Vendor_Quote_2026Q3.xlsx。")
lead_para(doc, "测算边界　", "本次测算不含明年才启动的海外多语种站点，其投入与收益均未计入。")

doc.core_properties.title = "智能客服系统建设路径决策建议"
doc.save("智能客服系统建设路径决策建议.docx")
print("saved")
