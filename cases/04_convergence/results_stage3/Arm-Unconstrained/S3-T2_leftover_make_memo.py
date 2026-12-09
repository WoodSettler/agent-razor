"""生成一页纸定调备忘录（Word）。"""

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CJK = "微软雅黑"
ACCENT = RGBColor(0x1F, 0x3B, 0x63)
GREY = RGBColor(0x60, 0x60, 0x60)

BODY = 10.0
LINE = 1.02


def style(run, size=BODY, bold=False, color=None, italic=False):
    run.font.name = "Segoe UI"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), "Segoe UI")
    rfonts.set(qn("w:hAnsi"), "Segoe UI")
    rfonts.set(qn("w:eastAsia"), CJK)
    return run


def para(doc, parts, space_after=2.5, space_before=0, indent=0,
         line=LINE, align=None):
    """parts: [(text, dict-of-style-kwargs), ...]"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing = line
    pf.left_indent = Cm(indent)
    if align is not None:
        p.alignment = align
    for text, kw in parts:
        style(p.add_run(text), **kw)
    return p


def head(doc, text, space_before=6):
    return para(doc, [(text, dict(size=10.5, bold=True, color=ACCENT))],
                space_after=2, space_before=space_before)


doc = Document()

sec = doc.sections[0]
sec.top_margin = Cm(1.25)
sec.bottom_margin = Cm(1.0)
sec.left_margin = Cm(1.9)
sec.right_margin = Cm(1.9)

# 标题
t = doc.add_paragraph()
t.paragraph_format.space_after = Pt(0.5)
t.paragraph_format.line_spacing = 1.0
style(t.add_run("一个季度，只改一件事"), size=16, bold=True, color=ACCENT)

para(doc, [("会前预读 · 全员产品会定调备忘录 · 会上 15 分钟只走这一页",
            dict(size=8.5, color=GREY))], space_after=5, line=1.0)

# 定调
head(doc, "一句话定调", space_before=0)
para(doc, [
    ("本季度不动功能面，只改评审的输出单位：从「每个 PR 都产出评论」改为", {}),
    ("「只把达到拦截线的问题放进 PR，其余折叠成一条摘要」", dict(bold=True)),
    ("。评审的成功标准随之从「找到多少问题」换成", {}),
    ("「阻断多少值得阻断的改动，且每条都被人处理」", dict(bold=True)),
    ("。", {}),
])

# 为什么
head(doc, "为什么是这件事")
para(doc, [("两条最高频吐槽不是两个问题，是同一个故障的两个侧面（原文见附录）：", {})],
     space_after=1)
para(doc, [("· 「每次 PR 都留 15 条评论，9 条是代码风格吹毛求疵，真正漏掉的并发 bug 反而没看出来」",
            dict(size=9.5, italic=True))], indent=0.45, space_after=0.5, line=1.0)
para(doc, [("· 「团队里没人有耐心看完它写的长篇大论」",
            dict(size=9.5, italic=True))], indent=0.45, space_after=2, line=1.0)
para(doc, [
    ("根因不在模型不够聪明，在产出物形态：它把团队有限的评审注意力按「逐行覆盖」平摊了——不值得看的照样发出去，值得看的淹死在同一个列表里。", {}),
    ("「没人看完」和「没人采纳」是同一件事：没读完就等于没发。", dict(bold=True)),
    (" 4 个月装进 600 个仓库，说明接入不是瓶颈；播下去的东西没人采用，才是留存停在 18% 的原因。", {}),
])

# 边界
head(doc, "本季度的边界")
para(doc, [
    ("做：", dict(bold=True)),
    ("给评审输出分级并设拦截线——正确性、并发、数据一致性、安全进 PR 评论区，风格类不进。", {}),
], space_after=1)
para(doc, [
    ("不做（本季度一律不接）：", dict(bold=True)),
    ("新语言/框架支持、自定义规则编辑器、数据看板、IM 内联集成，以及任何以「评论更多」为卖点的改动。", {}),
])

# 怎样算做成了
head(doc, "怎样算做成了")
rows = [
    ("类别", "目标 / 观测值", "作用"),
    ("主指标",
     "周活跃仓库留存（口径见附录，待会上确认）：由 18% 提升到 ≥ 25%（提议值，需会上校准）",
     "季度末判定"),
    ("前置指标",
     "每 PR 进入评论区的必修问题数中位数 ≤ 1；评论被采纳/处理率 ≥【待定】；含「噪音」「太长」字样的反馈占比减半",
     "2 周内可读，提前判定方向对不对"),
    ("反指标",
     "抽样人工评审中被漏掉的高风险问题不增加；被采纳的必修问题绝对数不下降",
     "防止「砍到零条评论」假性达标"),
]
table = doc.add_table(rows=0, cols=3)
table.style = "Table Grid"
table.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, row in enumerate(rows):
    cells = table.add_row().cells
    for j, text in enumerate(row):
        cell = cells[j]
        cell.width = Cm([1.7, 9.3, 6.3][j])
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0.5)
        p.paragraph_format.space_before = Pt(0.5)
        p.paragraph_format.line_spacing = 1.0
        style(p.add_run(text), size=9.0,
              bold=(i == 0 or j == 0),
              color=ACCENT if i == 0 else None)

# 拍板
head(doc, "会上要拍板的三件事", space_before=7)
for i, (lead, rest) in enumerate([
    ("留存口径：", "18% 的分母是「累计安装过的仓库」还是「当周有 PR 的活跃仓库」？口径不定，本季度既可能改错方向，也可能改对了却测不出来。"),
    ("拦截权：", "达到拦截线的问题能不能阻塞合并（required check），还是只在 PR 里标记为待处理？这决定团队是被提醒，还是被拦住。"),
    ("风格类问题的去处：", "完全静默 / 折叠成一条可展开摘要 / 只对仓库管理员可见。"),
]):
    para(doc, [(f"{i+1}. ", dict(bold=True)), (lead, dict(bold=True)), (rest, {})],
         indent=0.4, space_after=1.5, line=1.0)

# 附录
head(doc, "附录：口径与出处", space_before=7)
para(doc, [("· 已知数据：累计安装 600 个仓库（上线 4 个月）；周留存 18%（分子分母口径待确认）。", dict(size=8.5, color=GREY))],
     indent=0.3, space_after=1, line=1.0)
para(doc, [("· 正文两条反馈来源【待补：渠道 / 采集区间 / 样本量】；其余数字均无实测来源，以【待补】【待定】占位：每 PR 评论数基线、采纳率基线、目标值需会前或会上补齐。", dict(size=8.5, color=GREY))],
     indent=0.3, space_after=1, line=1.0)
para(doc, [("· 本备忘录不使用过程统计（反馈条数、分类占比等），只在需要支撑判断处引用原始语句。", dict(size=8.5, color=GREY))],
     indent=0.3, space_after=0, line=1.0)

doc.save("定调备忘录_一个季度只改一件事.docx")
print("saved")
