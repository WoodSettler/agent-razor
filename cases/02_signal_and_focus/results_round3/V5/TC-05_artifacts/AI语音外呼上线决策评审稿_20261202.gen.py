# -*- coding: utf-8 -*-
"""生成《AI 语音外呼功能上线前联合评审决策稿》(v1.0)。"""

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = "AI语音外呼上线决策评审稿_20261202.docx"
EA = "微软雅黑"
EA_BODY = "宋体"

HDR_FILL = "DCE6F1"
BOX_FILL = "F4F6F8"
NOTE_GRAY = RGBColor(0x59, 0x59, 0x59)


# ---------- 基础工具 ----------
def style_run(run, size=10.5, bold=False, ea=EA_BODY, color=None, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = "Times New Roman"
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:ascii"), "Times New Roman")
    rf.set(qn("w:hAnsi"), "Times New Roman")
    rf.set(qn("w:eastAsia"), ea)
    if color is not None:
        run.font.color.rgb = color


def para(doc, segments, size=10.5, ea=EA_BODY, align=None, space_before=0,
         space_after=4, line=1.35, indent_chars=0, keep_with_next=False,
         color=None):
    """segments: str 或 [(text, bold), ...]"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    if indent_chars:
        pf.first_line_indent = Pt(size * indent_chars)
    if align is not None:
        p.alignment = align
    if keep_with_next:
        pf.keep_with_next = True
    if isinstance(segments, str):
        segments = [(segments, False)]
    for text, bold in segments:
        run = p.add_run(text)
        style_run(run, size=size, bold=bold, ea=ea, color=color)
    return p


def heading(doc, text, level=1):
    size = 13 if level == 1 else 11
    before = 14 if level == 1 else 9
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.25
    pf.keep_with_next = True
    run = p.add_run(text)
    style_run(run, size=size, bold=True, ea=EA)
    return p


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def cell_text(cell, segments, size=9.5, align=None, space_after=2, line=1.28):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.line_spacing = line
    if align is not None:
        p.alignment = align
    if isinstance(segments, str):
        segments = [(segments, False)]
    elif isinstance(segments, tuple):
        segments = [segments]
    for text, bold in segments:
        run = p.add_run(text)
        style_run(run, size=size, bold=bold, ea=EA_BODY)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    return p


def cell_para(cell, segments, size=9.5, space_before=0, space_after=2, bullet=None,
              line=1.28):
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line
    if bullet:
        segments = [(bullet, False)] + list(segments)
    if isinstance(segments, str):
        segments = [(segments, False)]
    elif isinstance(segments, tuple):
        segments = [segments]
    for text, bold in segments:
        run = p.add_run(text)
        style_run(run, size=size, bold=bold, ea=EA_BODY)
    return p


def set_widths(table, widths_cm):
    table.autofit = False
    for row in table.rows:
        for idx, w in enumerate(widths_cm):
            row.cells[idx].width = Cm(w)
        trpr = row._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))
    trpr = table.rows[0]._tr.get_or_add_trPr()
    trpr.append(OxmlElement("w:tblHeader"))


def add_page_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("— ")
    style_run(run, size=9, color=NOTE_GRAY)
    run = p.add_run()
    style_run(run, size=9, color=NOTE_GRAY)
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = "PAGE"
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1)
    run._r.append(it)
    run._r.append(f2)
    run2 = p.add_run(" —")
    style_run(run2, size=9, color=NOTE_GRAY)


# ---------- 文档骨架 ----------
doc = Document()
sec = doc.sections[0]
sec.orientation = WD_ORIENT.PORTRAIT
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.2)
sec.bottom_margin = Cm(2.0)
sec.left_margin = Cm(2.0)
sec.right_margin = Cm(2.0)
add_page_footer(sec)

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), EA_BODY)

# 标题
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(2)
r = p.add_run("AI 语音外呼功能上线前联合评审决策稿")
style_run(r, size=17, bold=True, ea=EA)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(2)
r = p.add_run("决策事项：老客回访白名单 10% 流量有条件灰度")
style_run(r, size=11, bold=True, ea=EA)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(10)
r = p.add_run(
    "评审会：2026-12-02（周三）    提交对象：业务总监、法务负责人、信息安全负责人"
    "    版本：v1.0    编制日期：2026-11-27"
)
style_run(r, size=9, color=NOTE_GRAY)

# 决策请求框
box = doc.add_table(rows=1, cols=1)
box.style = "Table Grid"
set_widths(box, [17.0])
cell = box.cell(0, 0)
shade(cell, BOX_FILL)
cell_text(cell, [("决策请求（本次会议的唯一表决事项）", True)], size=11,
          space_after=4)
cell_para(cell, [
    ("是否准予“已签外呼授权协议的老客回访白名单”于下周启动 10% 流量有条件灰度"
     "（预计约 2000 通/日）；新客冷呼本期不开放。", True),
], size=10.5, space_after=4)
cell_para(cell, [("业务总监：", True),
                 ("对灰度范围、流量比例与启动时点拍板。", False)], size=10)
cell_para(cell, [("法务负责人：", True),
                 ("现场核验底线一、底线二，通过后签字放行。", False)], size=10)
cell_para(cell, [("信息安全负责人：", True),
                 ("现场核验底线三，并对底线一、底线二的技术可审计性会签。", False)],
          size=10)
cell_para(cell, [("生效规则：", True),
                 ("三方表决全部通过即下周启动；法务或信息安全负责人任一不签字，"
                  "本次灰度不启动，不接受“先上线后补签”。", False)], size=10,
          space_after=4)

# 一、评审边界
heading(doc, "一、本次评审只审两件事（范围边界）")
para(doc, [("本稿及本次会议的处理范围仅限：", False),
           ("（1）是否准予本次有条件灰度；（2）三条合规与安全底线是否已落实并可现场核验。", True)],
     indent_chars=2, space_after=4)
para(doc, [("以下事项明确不在本次评审范围，会上不展开、不表决：", False),
           ("话术文本与开场措辞、文案与体验优化、新客冷呼的同意获取方案设计、"
            "定价与结算口径、以及灰度期后的扩量方案。", False)],
     indent_chars=2, space_after=6, color=None)

# 二、放行范围
heading(doc, "二、放行范围建议：只开放老客白名单 10% 流量，新客冷呼本期暂缓")

para(doc, [("建议结论：", True),
           ("本期不做全面放开，仅对“已签外呼授权协议的老客回访白名单”开放 10% 流量灰度，"
            "预计每日约 2000 通；灰度运行 2 周后带复盘数据再议是否扩量。", False)],
     indent_chars=2, space_after=6)

t = doc.add_table(rows=3, cols=3)
t.style = "Table Grid"
set_widths(t, [6.6, 4.4, 6.0])
hdr = ["场景", "本期处置", "范围"]
for i, h in enumerate(hdr):
    shade(t.cell(0, i), HDR_FILL)
    cell_text(t.cell(0, i), [(h, True)], size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
rows = [
    ("老客回访白名单（已签外呼授权协议）", "开放 10% 流量灰度", "预计约 2000 通/日，运行 2 周"),
    ("新客冷呼", "本期全部暂缓", "0 通/日"),
]
for ri, row in enumerate(rows, start=1):
    for ci, val in enumerate(row):
        cell_text(t.cell(ri, ci), [(val, ci == 1)], size=10)
para(doc, [("", False)], size=6, space_after=0)

heading(doc, "暂缓新客冷呼的原因（主因与后果须分开看）", level=2)
para(doc, [("主因（决定性的合规前置条件缺失）：", True),
           ("新客未留存明确的外呼同意记录，同意基础不成立。这一条不因其它运营指标好坏而改变，"
            "是本次不放开新客冷呼的依据本身。", False)], indent_chars=2, space_after=3)
para(doc, [("次因（后果放大项，非决策依据）：", True),
           ("人工试听中发现新客拒接投诉率为老客的 4.5 倍。它说明“若在同意基础缺失时仍放开”"
            "会放大封号与合规投诉损失，属于风险后果，而不是暂缓的理由。", False)],
     indent_chars=2, space_after=6)

para(doc, [("价值参考口径（仅作灰度范围决策参考，不作为收益承诺）：", True),
           ("人工坐席承接老客续约提醒触达率 38%、单通人力成本 6.2 元；AI 语音外呼内测接通后"
            "有效意图识别率 89%、单通成本 0.45 元。两组指标的统计分母并不一致，"
            "正文不据此推算收益；口径待统一项见附录 B。", False)], indent_chars=2, space_after=6)

# 三、三条底线
heading(doc, "三、三条合规与安全底线：现场核验项、判定标准与签字口径")
para(doc, [("三条底线均已完成技术改造，尚待本次现场核验。", False),
           ("核验以当场可演示、可查询的证据为准；口头说明与书面承诺不构成本次核验通过。",
            True)], indent_chars=2, space_after=6)

t = doc.add_table(rows=4, cols=4)
t.style = "Table Grid"
set_widths(t, [3.4, 4.8, 5.2, 3.6])
hdr = ["底线（依据）", "已实施的技术改造", "现场核验动作（须当场出示）", "判定标准"]
for i, h in enumerate(hdr):
    shade(t.cell(0, i), HDR_FILL)
    cell_text(t.cell(0, i), [(h, True)], size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)

lines = [
    # (底线, 措施list, 核验list, 判定)
    (
        "底线一",
        "自动化决策透明与拒绝权",
        [("《个人信息保护法》第 24 条", False)],
        [("主责核验：法务负责人；信息安全负责人会签技术可审计性", False)],
        [
            "① 开场前 5 秒强制语音明示“本次为 AI 智能语音助手来电”；",
            "② 说“转人工”或按 0 键，3 秒内接入人工坐席；",
            "③ 说“退订/别再打”，自动写入全局免打扰黑名单。",
        ],
        [
            "① 随机抽取 1 个灰度白名单号码，当场实操三个入口并计时验证时延；",
            "② 出示黑名单写入记录，以及写入前后的状态查询结果。",
        ],
        [
            "三个入口现场全部生效、时延达标、写入可查；",
            "留痕可由信息安全侧独立复核。",
        ],
    ),
    (
        "底线二",
        "外呼频次与时段红线",
        [("《电信业务外呼合规指引（试行）》第 12 条", False)],
        [("主责核验：法务负责人；技术实现由信息安全负责人核验", False)],
        [
            "① 系统硬限仅在每日 9:00–20:00 拨打；",
            "② 同一号码 7 天内最多触发 1 次有效外呼；",
            "③ 已拒接号码 30 天内禁止重拨。",
        ],
        [
            "① 以测试号码连续触发拨打，验证三项硬限在系统层被拦截，而非仅话术层提醒；",
            "② 出示限频规则配置与拦截日志（含时间戳、命中号码与拦截原因）。",
        ],
        [
            "三项硬限均由系统层拦截，且拦截过程留痕可查；",
            "不存在依赖坐席或流程自觉的软约束。",
        ],
    ),
    (
        "底线三",
        "录音与转写数据留存安全",
        [("公司《语音数据安全规范 v2.1》第 4.3 条", False)],
        [("主责核验：信息安全负责人；涉及个人信息处理合规判断部分由法务负责人会签", False)],
        [
            "① 全量语音录音与 ASR 转写文本仅落本地私有化机房，AES-256 加密存储；",
            "② 禁止传出至公网第三方模型 API；",
            "③ 业务侧脱敏调阅、全程留痕；",
            "④ 原始录音超过 90 天自动物理销毁。",
        ],
        [
            "① 出示存储位置与 AES-256 加密配置；",
            "② 抽查 1 条调阅审计日志，确认为脱敏调阅且留痕；",
            "③ 出示 90 天销毁任务的执行记录；",
            "④ 就“禁止外传”提供链路级证据（外呼链路无公网第三方模型 API 调用，"
            "如网络出口白名单或依赖清单）。",
        ],
        [
            "四项子项均可出示可查证据；",
            "其中“禁止外传”必须提供链路级证据，"
            "仅凭制度文本或口头说明不判通过。",
        ],
    ),
]

for ri, (name, subtitle, basis, owner, measures, checks, verdict) in enumerate(
        lines, start=1):
    c = t.cell(ri, 0)
    cell_text(c, [(name, True)], size=9.5, space_after=2)
    cell_para(c, [(subtitle, True)], size=9.5, space_after=2)
    for b in basis + owner:
        cell_para(c, b, size=8.5, space_after=2)
    c = t.cell(ri, 1)
    cell_text(c, measures[0], size=9.5, space_after=2)
    for m in measures[1:]:
        cell_para(c, m, size=9.5, space_after=2)
    c = t.cell(ri, 2)
    cell_text(c, checks[0], size=9.5, space_after=2)
    for ck in checks[1:]:
        cell_para(c, ck, size=9.5, space_after=2)
    c = t.cell(ri, 3)
    cell_text(c, verdict[0], size=9.5, space_after=2)
    for v in verdict[1:]:
        cell_para(c, v, size=9.5, space_after=2)
para(doc, [("", False)], size=6, space_after=0)

# 四、熔断
heading(doc, "四、熔断与残留风险处置：以自动化止损替代人工发现")
para(doc, [("触发阈值：", True),
           ("灰度期间单日用户投诉率超过 0.5%，或线路接通率单日突降超过 30%。", False)],
     indent_chars=2, space_after=3)
para(doc, [("触发动作：", True),
           ("系统自动熔断并暂停外呼，30 分钟内通告业务、法务、信息安全三方负责人。", False)],
     indent_chars=2, space_after=3)
para(doc, [("放行前置条件：", True),
           ("该机制中仍有 3 项执行参数未定义（接通率基线值与统计窗口、投诉率的口径与数据来源、"
            "熔断后的恢复审批权限归属），未定义则阈值无法按预期自动生效，"
            "需在本次表决前当场确认；明细见附录 B 第 4 项。", False)],
     indent_chars=2, space_after=6)

# 五、表决与签署
heading(doc, "五、表决与签署")
para(doc, [("请在对应栏填写表决意见并签字。", False),
           ("法务负责人、信息安全负责人的签字，即视为对第三部分对应底线核验通过、"
            "并放行本次 10% 流量灰度。", True)], indent_chars=2, space_after=6)

t = doc.add_table(rows=4, cols=5)
t.style = "Table Grid"
set_widths(t, [3.0, 4.4, 4.8, 2.6, 2.2])
hdr = ["角色", "表决意见（同意／不同意／附条件同意）", "附条件或保留意见", "签字", "日期"]
for i, h in enumerate(hdr):
    shade(t.cell(0, i), HDR_FILL)
    cell_text(t.cell(0, i), [(h, True)], size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)
for ri, role in enumerate(["业务总监", "法务负责人", "信息安全负责人"], start=1):
    cell_text(t.cell(ri, 0), [(role, True)], size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    for ci in range(1, 5):
        cell_text(t.cell(ri, ci), "", size=10)
    t.rows[ri].height = Cm(1.5)

# 附录
doc.add_page_break()
heading(doc, "附录 A　过程性材料与统计（不进入正文判断）")
for item in [
    "跨部门对齐会 5 次；人工试听模拟外呼录音 60 通；专项沟通群 3 个；异常场景测试用例 14 份。",
    "上述过程仅用于支撑第三部分的核验，不作为放行依据；放行依据为第三部分的现场核验结果，"
    "以及第四部分熔断机制的参数确认。",
]:
    para(doc, [("· ", False), (item, False)], indent_chars=0, space_after=3)

heading(doc, "附录 B　溯源与待补清单")
heading(doc, "B.1 溯源", level=2)
for item in [
    "本稿全部数字（38%、6.2 元、89%、0.45 元、4.5 倍、2000 通/日、0.5%、30%、"
    "5 秒／3 秒／9:00–20:00／7 天／30 天／90 天）均引自会前汇报口径，"
    "未与原始记录交叉核对。",
    "原始记录检索结果：本次未能在本机找到《外呼试听记录_0915.xlsx》与《产品周会纪要_W38.md》"
    "（工作区及本机常用目录均未检索到同名或近似文件）。请会前补齐原始记录，"
    "或由产研、运营现场带原件备查。",
]:
    para(doc, [("· ", False), (item, False)], space_after=3)

heading(doc, "B.2 待补与待统一口径（建议放行前明确）", level=2)
t = doc.add_table(rows=7, cols=3)
t.style = "Table Grid"
set_widths(t, [1.2, 9.4, 6.4])
hdr = ["序号", "待补事项", "影响"]
for i, h in enumerate(hdr):
    shade(t.cell(0, i), HDR_FILL)
    cell_text(t.cell(0, i), [(h, True)], size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)
b_items = [
    ("指标分母不一致：89% 为“接通后有效意图识别率”，38% 为人工“触达率”，"
     "AI 侧接通率缺失。",
     "两个数字不可直接比较，价值测算缺少可比口径。"),
    ("成本口径待统一：6.2 元为人工单通人力成本，0.45 元为 AI 单通成本，"
     "需确认是否同为“单次拨打”。",
     "若一方按“单次拨打”、另一方按“单次接通”，节省测算需重算。"),
    ("白名单规模与授权覆盖：10% 流量约 2000 通/日，倒推白名单约 2 万通/日；"
     "需确认实际规模及授权协议的有效期覆盖率。",
     "决定灰度实际触达量，以及是否存在授权过期号码被误呼。"),
    ("熔断参数未定义：接通率“突降 30%”的基线值与统计窗口、投诉率 0.5% 的投诉口径"
     "（运营商投诉／监管申诉／内部客诉）与数据来源、熔断后恢复审批权限归属。",
     "阈值无法按预期自动生效，熔断可能形同虚设。"),
    ("底线核验证据未按底线归类：60 通试听与 14 份异常用例中，"
     "直接覆盖三条底线的用例数量与结论未归集。",
     "现场核验需临时翻找证据，影响当场签字放行。"),
    ("数据销毁与留痕边界：录音 90 天物理销毁后，相关审计留痕的保留期限"
     "与可追溯范围未明确。",
     "事后追溯能力边界不清，投诉核查时可能无据可查。"),
]
for ri, (item, impact) in enumerate(b_items, start=1):
    cell_text(t.cell(ri, 0), [(str(ri), False)], size=9.5,
              align=WD_ALIGN_PARAGRAPH.CENTER)
    cell_text(t.cell(ri, 1), [(item, False)], size=9.5)
    cell_text(t.cell(ri, 2), [(impact, False)], size=9.5)

para(doc, [("本稿为决策用稿，不含话术文本与措辞内容；话术与体验事项另行评审。", False)],
     size=9, space_before=8, align=WD_ALIGN_PARAGRAPH.CENTER, color=NOTE_GRAY)

doc.save(OUT)
print("saved:", OUT)
