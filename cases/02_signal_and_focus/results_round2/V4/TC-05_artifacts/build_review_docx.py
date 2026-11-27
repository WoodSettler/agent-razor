# -*- coding: utf-8 -*-
"""生成《AI 语音外呼功能上线前联合评审稿》Word 文档。"""

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = "AI语音外呼上线前联合评审稿_20261202.docx"

BODY_FONT = "宋体"
HEAD_FONT = "微软雅黑"
BODY_SIZE = 10.5
TABLE_SIZE = 9

# ---------------------------------------------------------------- helpers

def style_run(run, name=BODY_FONT, size=BODY_SIZE, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), name)
    return run


def para(doc, text="", style=None, size=BODY_SIZE, bold=False, font=BODY_FONT,
         align=None, space_before=0, space_after=6, indent=None, color=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.25
    if indent is not None:
        pf.left_indent = Cm(indent)
    if text:
        style_run(p.add_run(text), name=font, size=size, bold=bold, color=color)
    return p


def rich(doc, segments, size=BODY_SIZE, space_before=0, space_after=6, indent=None):
    """segments: list of (text, bold) tuples."""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.25
    if indent is not None:
        pf.left_indent = Cm(indent)
    for text, bold in segments:
        style_run(p.add_run(text), size=size, bold=bold)
    return p


def h1(doc, text):
    return para(doc, text, size=14, bold=True, font=HEAD_FONT,
                space_before=16, space_after=8,
                color=RGBColor(0x1F, 0x38, 0x64))


def h2(doc, text):
    return para(doc, text, size=11.5, bold=True, font=HEAD_FONT,
                space_before=10, space_after=6,
                color=RGBColor(0x2E, 0x54, 0x96))


def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    trPr.append(el)


def make_table(doc, headers, rows, widths, header_fill="D9E2F3"):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    hdr = t.rows[0]
    for i, htext in enumerate(headers):
        c = hdr.cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        style_run(p.add_run(htext), name=HEAD_FONT, size=TABLE_SIZE, bold=True)
        shade(c, header_fill)
    repeat_header(hdr)
    no_split(hdr)
    for r in rows:
        row = t.add_row()
        no_split(row)
        for i, val in enumerate(r):
            c = row.cells[i]
            c.text = ""
            p = c.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.1
            style_run(p.add_run(str(val)), size=TABLE_SIZE)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    return t


def sign_block(doc, verifier_label):
    rich(doc, [("核验结论：", True), ("□通过    □不通过    □有条件通过", False)],
         space_before=4, space_after=4)
    rich(doc, [(f"核验人（{verifier_label}）签字：____________    日期：__________", False)],
         space_after=2)
    rich(doc, [("经办人（项目组）签字：____________    日期：__________", False)],
         space_after=10)


def note(doc, label, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(8)
    pf.line_spacing = 1.25
    pf.left_indent = Cm(0.4)
    style_run(p.add_run(label), size=10, bold=True, color=RGBColor(0xC0, 0x00, 0x00))
    style_run(p.add_run(text), size=10)
    return p


def add_page_number_footer(doc):
    footer = doc.sections[0].footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    style_run(p.add_run("AI 语音外呼上线前联合评审稿 · 内部限参会人 · 第 "), size=8)
    run = p.add_run()
    style_run(run, size=8)
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = "PAGE"
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1); run._r.append(it); run._r.append(f2)
    style_run(p.add_run(" 页"), size=8)


# ---------------------------------------------------------------- document

doc = Document()

# default style
normal = doc.styles["Normal"]
normal.font.name = BODY_FONT
normal.font.size = Pt(BODY_SIZE)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.left_margin = Cm(2.2)
sec.right_margin = Cm(2.2)
sec.top_margin = Cm(2.2)
sec.bottom_margin = Cm(2.0)
USABLE = 21.0 - 4.4  # 16.6 cm

add_page_number_footer(doc)

# ---- 标题
para(doc, "AI 语音外呼功能上线前联合评审稿", size=19, bold=True, font=HEAD_FONT,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4,
     color=RGBColor(0x1F, 0x38, 0x64))
para(doc, "决策事项：是否准予下周启动「老客回访白名单」有条件灰度上线",
     size=11, bold=True, font=HEAD_FONT, align=WD_ALIGN_PARAGRAPH.CENTER,
     space_after=12, color=RGBColor(0x40, 0x40, 0x40))

make_table(
    doc,
    ["项目", "内容"],
    [
        ["会议名称", "《AI 语音外呼功能上线前联合评审会》"],
        ["会议时间", "2026 年 12 月 2 日（周三）"],
        ["提交主体", "AI 语音外呼项目组（产研 / 运营）"],
        ["参会拍板人", "业务总监、法务负责人、信息安全负责人"],
        ["文档性质", "上线决策评审稿 v1.0 · 内部限参会人"],
        ["本稿范围", "仅就「是否放行」与「三条合规底线是否落实」表决；不含话术文本评审（见附录 C）"],
    ],
    widths=[3.2, 13.4],
)

# ---- 0 决策摘要
h1(doc, "一、决策摘要（结论先行）")

rich(doc, [("待决事项：", True),
           ("是否准予下周启动 AI 语音外呼有条件灰度上线——仅面向「已签外呼授权协议的老客回访白名单」开放 10% 流量（约 2,000 通/日），新客冷呼场景全部暂缓。", False)])

rich(doc, [("项目组建议：有条件准予启动。", True),
           ("条件为：三条合规底线经法务与信息安全负责人现场核验通过并签字，且第 7 节关键前置条件（R1、R3、R4、R6）当场闭环。", False)])

rich(doc, [("建议不采纳的方案：", True),
           ("① 全量放开——新客未留存明确外呼同意记录，试听中新客拒接投诉率为老客的 4.5 倍，直接全量放开大概率触发运营商封号与合规投诉；② 新客冷呼——同上，本期暂缓，待 2 周灰度复盘后另议。", False)])

rich(doc, [("兜底安排：", True),
           ("灰度期单日投诉率 > 0.5% 或线路接通率突降 > 30%，系统自动熔断并 30 分钟内通告三方负责人（见第 6 节）。", False)])

rich(doc, [("表决方式：", True),
           ("三方负责人按各自判断范围逐项表态（同意 / 有条件同意 / 不同意）并签字，任一方不同意即不启动灰度（见第 2 节）。", False)])

# ---- 1 表决与签字
h1(doc, "二、表决事项与签字")
rich(doc, [("本表为本次评审的唯一表决记录。三方就各自判断范围分别签字，任一方「不同意」即不启动灰度。", False)],
     space_after=6)

make_table(
    doc,
    ["角色", "表决范围（拍板什么）", "表决结论", "签字", "日期"],
    [
        ["业务总监",
         "灰度范围、规模与时长（10% / 约 2,000 通/日 / 2 周）；业务价值口径确认",
         "□同意\n□有条件同意\n□不同意", "", ""],
        ["法务负责人",
         "底线一（自动化决策透明与拒绝权）、底线二（外呼频次与时段红线）核验结论",
         "□同意\n□有条件同意\n□不同意", "", ""],
        ["信息安全负责人",
         "底线三（录音与转写数据留存安全）核验结论",
         "□同意\n□有条件同意\n□不同意", "", ""],
        ["三方共同",
         "是否准予下周启动有条件灰度上线",
         "□准予\n□有条件准予\n□不准予", "", ""],
    ],
    widths=[2.6, 7.0, 2.9, 2.1, 2.0],
)

# ---- 2 灰度边界
h1(doc, "三、灰度边界：本期放行与暂缓清单")

make_table(
    doc,
    ["维度", "本期放行", "本期暂缓", "放行 / 暂缓依据"],
    [
        ["客群范围", "已签外呼授权协议的老客回访白名单", "新客冷呼、无授权名单", "新客未留存明确外呼同意记录"],
        ["流量比例", "10%", "其余 90%", "以最小可控规模验证真实流量表现"],
        ["规模", "约 2,000 通/日", "—", "10% 流量对应的预估日均可外呼量"],
        ["时长", "2 周，到期复盘后另议", "长期开放", "复盘前不扩大"],
        ["拨打时段", "每日 9:00–20:00（系统硬限）", "其余时段", "底线二"],
        ["停止条件", "触发熔断阈值即自动暂停", "—", "第 6 节"],
    ],
    widths=[2.2, 4.6, 4.0, 5.8],
)

# ---- 3 业务价值
h1(doc, "四、业务价值与灰度必要性（含口径修正）")

h2(doc, "（一）可直接支撑放行的一项：成本")
rich(doc, [("人工坐席承接老客续约提醒单通人力成本 ", False), ("6.2 元", True),
           ("，AI 语音外呼单通成本 ", False), ("0.45 元", True),
           ("，单通差 ", False), ("5.75 元", True),
           ("。按 2,000 通/日测算，日节省约 ", False), ("1.15 万元", True),
           ("；2 周（按 10 个工作日）约 ", False), ("11.5 万元", True), ("。", False)])
note(doc, "【口径待确认】",
     "上述测算假设 AI 单通成本 0.45 元已包含转人工兜底通话、线路与算力分摊。若该值为纯 AI 通话成本、不含兜底，实际节省须按转人工率下调。此假设请业务侧现场确认（见 R1 与附录 A4）。")

h2(doc, "（二）不可直接引用的一项：38% 与 89% 不同维，不能并列")
rich(doc, [("人工坐席 ", False), ("38%", True), (" 是「触达率」，AI 内测 ", False), ("89%", True),
           (" 是「接通后有效意图识别率」，二者分子与分母均不同，", False),
           ("不能表述为「从 38% 提升到 89%」", True),
           ("。本节不将其作为收益结论。", False)])
rich(doc, [("灰度期须在同一口径下采集 AI 侧接通率与有效触达率，方可与 38% 形成可比结论（见 6.3）。", False)])

h2(doc, "（三）样本强度限制：只支持灰度，不支持全量")
rich(doc, [("89% 基于 ", False), ("60 通", True),
           ("人工试听样本，该样本量下的 95% 置信区间约为 ", False), ("±8 个百分点（约 78%–94%）", True),
           ("，且样本为模拟外呼录音内测、非真实流量。该证据强度足以支持「小流量灰度验证」，不足以支持「全量放开」——这正是本期只申请 10% 灰度的直接理由。", False)])

doc.add_page_break()

# ---- 4 三条底线
h1(doc, "五、三条合规与安全底线核验表")
rich(doc, [("以下三条为放行的硬性前提，由法务负责人（底线一、二）与信息安全负责人（底线三）现场逐条核验并签字。", False),
           ("任一条不通过即不放行。", True)],
     space_after=8)

h2(doc, "底线一　自动化决策透明与拒绝权")
rich(doc, [("依据：", True),
           ("《中华人民共和国个人信息保护法》第二十四条——通过自动化决策方式向个人进行商业营销，应当同时提供不针对其个人特征的选项，或者向个人提供便捷的拒绝方式。", False)],
     space_after=6)
make_table(
    doc,
    ["核验项", "落地要求", "现场核验方式", "判定标准"],
    [
        ["① AI 身份语音明示", "开场 5 秒内以语音明示本次为 AI 智能语音助手来电",
         "系统配置只读查看 + 拨测录音与明示完成时间戳记录", "明示完成时间 ≤ 5 秒"],
        ["② 一键转人工", "用户说「转人工」或按 0 键，即在 3 秒内接入人工坐席",
         "现场拨测 3 例（语音转人工 2 例、按键 1 例）", "接入时延 ≤ 3 秒，且由人工坐席真实接起"],
        ["③ 便捷拒绝与退订", "用户说「退订 / 别再打」自动写入全局免打扰黑名单",
         "现场触发 1 例，查询黑名单写入记录", "T+0 生效，且下次拨打前即被拦截"],
    ],
    widths=[2.8, 4.9, 4.7, 4.2],
)
sign_block(doc, "法务负责人")
note(doc, "【本项待补】转人工兜底承载力未量化：",
     "底线一承诺 3 秒内接入人工坐席，但 2,000 通/日规模下的人工坐席排班与可承接转人工量上限尚未给出。若兜底坐席不足，底线一在真实流量首日即不可保证（见 R1）。")

h2(doc, "底线二　外呼频次与时段红线")
rich(doc, [("依据：", True), ("《电信业务外呼合规指引（试行）》第十二条。", False)], space_after=6)
make_table(
    doc,
    ["核验项", "落地要求", "现场核验方式", "判定标准"],
    [
        ["① 时段硬限", "仅在每日 9:00–20:00 拨打",
         "系统配置只读查看 + 边界时段拨测（8:59 / 20:01 各 1 例）",
         "边界外时段 100% 被拦截，且无人工绕过入口"],
        ["② 频次硬限", "同一号码 7 天内最多触发 1 次有效外呼",
         "对同一号码连续拨测 2 次，查看第 2 次拦截日志",
         "第 2 次被系统拦截；拦截为硬编码，非业务侧可改配置"],
        ["③ 拒接禁重拨", "已拒接号码 30 天内禁止重拨",
         "拨测 1 例，查看禁拨名单与到期时间", "禁拨 30 天生效且可查询"],
    ],
    widths=[2.8, 4.9, 4.7, 4.2],
)
sign_block(doc, "法务负责人")
note(doc, "【口径待补】",
     "「有效外呼」「接通」「拒接」三个词未定义，而系统硬限正是按这三个词实现。口径不明确则本项无法真正核验——请现场定义并写入规则版本号（见 R3）。")
note(doc, "【依据核对提示】",
     "截至本稿提交，公开渠道未能检索到名为《电信业务外呼合规指引（试行）》且含第十二条的规范文本。请法务负责人现场确认该指引的发布主体、文号/版本与现行有效性，并将原文附于本稿附件；若名称或条号有出入，以法务确认文本为准（见 R8）。另：公司自设时段硬限 9:00–20:00，严于公开报道中常见的禁呼窗口表述（如 21:00–次日 9:00，或 20:00–次日 8:00），属保守设定，方向安全。")

h2(doc, "底线三　录音与转写数据留存安全")
rich(doc, [("依据：", True), ("公司《语音数据安全规范 v2.1》第 4.3 条。", False)], space_after=6)
make_table(
    doc,
    ["核验项", "落地要求", "现场核验方式", "判定标准"],
    [
        ["① 数据不出域", "全量语音录音与 ASR 转写文本仅落本地私有化机房",
         "网络出站策略 / 白名单只读查看 + 出站访问审计记录",
         "无任何公网第三方模型 API 出站路径，且能出示运行期审计证据"],
        ["② 加密存储", "AES-256 加密存储",
         "存储加密配置查看 + 密钥管理归属说明",
         "加密算法明确，密钥保管责任到人且不与数据同域存放"],
        ["③ 禁止外传", "禁止传出至公网第三方模型 API",
         "ASR / 模型调用链路查看", "调用链路全部指向私有化机房内部"],
        ["④ 脱敏调阅留痕", "业务侧脱敏调阅，全量留痕",
         "抽查 1 条调阅审计日志", "日志含调阅人、时间、对象、目的，可完整追溯"],
        ["⑤ 到期销毁", "原始录音超过 90 天自动物理销毁",
         "销毁任务调度配置 + 最近一次执行记录", "销毁任务按期执行且有可验证记录"],
    ],
    widths=[2.8, 4.9, 4.7, 4.2],
)
sign_block(doc, "信息安全负责人")
note(doc, "【本项待补】90 天自动销毁与投诉举证、熔断取证存在冲突：",
     "若第 80 天发生投诉或触发熔断，按现行规则录音将在第 90 天被物理销毁，可能导致证据链提前灭失。需明确「涉诉 / 涉熔断记录冻结」例外规则（见 R4）。")

doc.add_page_break()

# ---- 5 残留风险与熔断
h1(doc, "六、残留风险与熔断机制")

h2(doc, "（一）灰度期主要残留风险")
make_table(
    doc,
    ["风险", "触发条件", "影响", "责任方"],
    [
        ["新客投诉风险", "新客冷呼", "合规投诉与运营商封号", "本期已通过「新客全部暂缓」消除"],
        ["转人工兜底不足", "真实流量转人工率高于坐席承载", "底线一失效、用户投诉上升", "业务（R1）"],
        ["频次口径歧义", "「有效外呼 / 拒接」定义不清", "硬限形同虚设、重复骚扰投诉", "产研 + 法务（R3）"],
        ["证据链灭失", "90 天销毁早于争议了结", "无法举证", "信息安全 + 法务（R4）"],
        ["数据出域", "模型调用走公网", "合规事故", "信息安全（R5）"],
    ],
    widths=[2.8, 4.4, 4.6, 4.8],
)

h2(doc, "（二）熔断阈值与动作")
make_table(
    doc,
    ["触发条件", "计算口径", "近似换算", "系统动作"],
    [
        ["单日用户投诉率 > 0.5%", "当日投诉通数 ÷ 当日外呼通数",
         "按 2,000 通/日折算 ≈ 日投诉 ≥ 10 通即触发", "自动暂停外呼，30 分钟内通告三方负责人"],
        ["线路接通率突降 > 30%", "当日接通率 vs 灰度前 3 日均值", "—", "同上"],
    ],
    widths=[3.4, 4.2, 4.8, 4.2],
)
note(doc, "【执行细则待补】",
     "熔断为硬停还是软停（在途通话如何收尾）、接通率基线的取数区间、30 分钟通告的渠道与值班责任人，均需在放行前明确（见 R6）。")

h2(doc, "（三）灰度期必采数据（为 2 周复盘预设判据）")
for item in [
    "AI 侧接通率、有效触达率（与人工 38% 同口径）",
    "通话成本构成（AI 通话 / 转人工兜底 / 线路与算力分摊）",
    "转人工请求量与实际接入时延分布",
    "投诉量、投诉类型、退订与免打扰写入量",
    "熔断触发次数与恢复耗时",
]:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    style_run(p.add_run(item), size=BODY_SIZE)
rich(doc, [("说明：", True),
           ("2 周复盘的通过 / 不通过判据须在放行前冻结，否则复盘将失去客观标准（见 R7）。", False)],
     space_before=4)

# ---- 6 前置条件
h1(doc, "七、前置条件（放行前须当场闭环）")
rich(doc, [("以下 8 项为本稿提出的放行前置条件。项目组自评：", False),
           ("R1、R3、R4、R5、R6、R7、R8 尚未闭环。", True)], space_after=6)
make_table(
    doc,
    ["编号", "前置条件", "责任方", "闭环方式 / 所需证据", "状态"],
    [
        ["R1", "转人工兜底承载力量化", "业务", "灰度期坐席排班表 + 可承接转人工量上限", "未闭环"],
        ["R2", "白名单授权有效性", "业务 + 产研", "白名单生成规则 + 授权撤回后从名单移除的时效（建议 T+0）", "待确认"],
        ["R3", "频次红线口径定义", "产研 + 法务", "「有效外呼 / 接通 / 拒接」定义写入规则版本", "未闭环"],
        ["R4", "销毁冻结例外", "信息安全 + 法务", "涉诉 / 涉熔断录音的冻结与延长留存规则", "未闭环"],
        ["R5", "数据出域运行证据", "信息安全", "出站策略 + 运行期出站审计记录（现仅有策略声明）", "未闭环"],
        ["R6", "熔断执行细则", "产研 + 业务", "硬停 / 软停、基线取数区间、通告渠道与值班人", "未闭环"],
        ["R7", "复盘判据冻结", "业务 + 产研", "2 周复盘的通过 / 不通过判据", "未闭环"],
        ["R8", "底线二依据核验", "法务", "指引原文、文号 / 版本与现行有效性确认", "未闭环"],
    ],
    widths=[1.3, 3.4, 2.5, 7.0, 2.4],
)

# ---- 7 结论
h1(doc, "八、放行结论与生效方式")
rich(doc, [("结论规则：", True)], space_after=4)
for item in [
    "三条底线全部核验通过并签字，且 R1、R3、R4、R6 闭环 → 有条件准予：签署《AI 语音外呼有条件灰度放行单》，按第 3 节边界启动。",
    "任一条底线核验不通过 → 不放行：整改后重新提交三方评审。",
    "三条底线通过，但 R1、R3、R4、R6 未全部闭环 → 降级为限制放行：灰度规模下调至 500 通/日，或整体顺延一周。",
]:
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.space_after = Pt(4)
    style_run(p.add_run(item), size=BODY_SIZE)
rich(doc, [("本稿效力：", True),
           ("本稿经三方签字后作为《有条件灰度放行单》的附件，与放行单同期归档。", False)],
     space_before=6)

doc.add_page_break()

# ---- 附录
h1(doc, "附录 A　口径、依据与溯源")

h2(doc, "A1　事实来源")
rich(doc, [("本稿全部业务数据与合规要求，来源于项目组本次评审交办的口径说明。", False)])

h2(doc, "A2　源文件核对情况（重要）")
rich(doc, [("交办说明提及原始测试与沟通记录存于 ", False), ("《外呼试听记录_0915.xlsx》", True),
           (" 与 ", False), ("《产品周会纪要_W38.md》", True),
           ("。经在会话工作区及本机常用目录检索，", False),
           ("未发现该两份文件，本稿未能据其交叉核对。", True)])
rich(doc, [("影响：", True),
           ("本稿数据（38%、6.2 元、89%、0.45 元、4.5 倍、60 通、14 份用例等）均为转述口径，未经原始记录验证。", False)])
rich(doc, [("处理建议：", True),
           ("会前补齐上述两份文件作为附件；若现场无法补齐，建议在表决结论中注明「数据以转述口径为准」。", False)])

h2(doc, "A3　法条与依据核对")
for item in [
    "《个人信息保护法》第二十四条：已核对公开文本，第二款明确「通过自动化决策方式向个人进行信息推送、商业营销，应当同时提供不针对其个人特征的选项，或者向个人提供便捷的拒绝方式」，与本稿底线一的请求一致。参考：https://ssfj.suining.gov.cn/zwgk/show/90cdd8f148ae44f29175ab8cca9f2658.html",
    "《电信业务外呼合规指引（试行）》第十二条：公开渠道未检索到同名规范文本，待法务现场确认（R8）。",
    "公司《语音数据安全规范 v2.1》第 4.3 条：内部文件，本稿无法核对，待信息安全负责人现场出示。",
]:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    style_run(p.add_run(item), size=10)

h2(doc, "A4　数据口径与假设")
for item in [
    "成本比较：6.2 元（人工单通人力成本）与 0.45 元（AI 单通成本）按同口径单通成本假设处理，未含转人工兜底成本。",
    "规模：2,000 通/日 = 10% 流量 × 预估日均可外呼量。",
    "统计：89% 基于 60 通样本，95% 置信区间约 ±8 个百分点，属宽区间估计，仅支持灰度验证。",
    "熔断换算：日投诉 ≥ 10 通，由 2,000 通/日 × 0.5% 折算。",
]:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    style_run(p.add_run(item), size=10)

h1(doc, "附录 B　准备工作留痕（过程记录，不进入正文判断）")
rich(doc, [("本轮评审准备工作量（转述口径）：跨部门对齐会 ", False), ("5 次", True),
           ("、人工试听模拟外呼录音 ", False), ("60 通", True),
           ("、专项沟通群 ", False), ("3 个", True),
           ("、异常场景测试用例 ", False), ("14 份", True), ("。", False)])
rich(doc, [("说明：", True),
           ("上述为本轮交办的数量口径，会议记录、试听明细与用例清单未见附件，如需作为核验证据请会前补齐。", False)])

h1(doc, "附录 C　本稿范围声明：不载入话术文本")
rich(doc, [("本稿不载入任何外呼话术文本。", True),
           ("开场明示 AI 身份、转人工、退订等话术的措辞，由法务单独版本化管理；本次评审仅就「明示义务是否成立、拒绝权是否可达」表决，不就具体措辞表决。", False)])
rich(doc, [("此边界意在避免评审焦点从「放行与底线」偏移至话术细节。", False)])

doc.save(OUT)
print("saved:", OUT)
