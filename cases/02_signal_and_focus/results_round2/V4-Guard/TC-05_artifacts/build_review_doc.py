# -*- coding: utf-8 -*-
"""生成《AI 语音外呼功能上线决策评审稿》docx。"""
import copy
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

FONT = "微软雅黑"
OUT = "AI语音外呼上线决策评审稿.docx"

ACCENT = "1F3864"      # 深蓝
ACCENT2 = "2E5496"
HDR_FILL = "D9E2F3"
BOX_FILL = "F2F5FB"
WARN_FILL = "FBE9E7"

doc = Document()

# ---------- 页面与默认样式 ----------
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.1)
sec.top_margin = Cm(2.0)
sec.bottom_margin = Cm(1.8)
USABLE = 21.0 - 2.1 * 2  # 16.8 cm

normal = doc.styles["Normal"]
normal.font.name = FONT
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.22


def set_font(run, size=10.5, bold=False, color=None, italic=False, name=FONT):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    for attr in ("w:eastAsia", "w:ascii", "w:hAnsi", "w:cs"):
        rFonts.set(qn(attr), name)


def para(text="", size=10.5, bold=False, color=None, align=None, style=None,
         space_before=0, space_after=4, indent=0, line=1.22):
    p = doc.add_paragraph(style=style)
    if text:
        set_font(p.add_run(text), size=size, bold=bold, color=color)
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    if indent:
        pf.left_indent = Cm(indent)
    if align:
        p.alignment = align
    return p


def rich(parts, size=10.5, align=None, space_before=0, space_after=4, indent=0, line=1.22):
    """parts: [(text, bold, color)]"""
    p = doc.add_paragraph()
    for t, b, c in parts:
        set_font(p.add_run(t), size=size, bold=b, color=c)
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    if indent:
        pf.left_indent = Cm(indent)
    if align:
        p.alignment = align
    return p


def h1(text, num=None):
    t = f"{num}  {text}" if num else text
    p = doc.add_paragraph()
    set_font(p.add_run(t), size=15, bold=True, color=ACCENT)
    pf = p.paragraph_format
    pf.space_before = Pt(16)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.1
    # 下划线条
    pPr = p._element.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), ACCENT2)
    bdr.append(bottom)
    pPr.append(bdr)
    return p


def h2(text):
    p = doc.add_paragraph()
    set_font(p.add_run(text), size=12, bold=True, color=ACCENT2)
    pf = p.paragraph_format
    pf.space_before = Pt(10)
    pf.space_after = Pt(4)
    return p


def h3(text):
    p = doc.add_paragraph()
    set_font(p.add_run(text), size=11, bold=True, color="333333")
    pf = p.paragraph_format
    pf.space_before = Pt(8)
    pf.space_after = Pt(3)
    return p


def bullet(text, size=10.5, indent=0.5, bold_head=None):
    p = doc.add_paragraph()
    set_font(p.add_run("▪ "), size=size, color=ACCENT2)
    if bold_head:
        set_font(p.add_run(bold_head), size=size, bold=True)
    set_font(p.add_run(text), size=size)
    pf = p.paragraph_format
    pf.left_indent = Cm(indent + 0.35)
    pf.first_line_indent = Cm(-0.35)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.2
    return p


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def cell_text(cell, text, size=9.5, bold=False, color=None, align=None, line=1.15):
    cell.text = ""
    first = True
    for seg in str(text).split("\n"):
        p = cell.paragraphs[0] if first else cell.add_paragraph()
        first = False
        if seg:
            set_font(p.add_run(seg), size=size, bold=bold, color=color)
        pf = p.paragraph_format
        pf.space_before = Pt(1)
        pf.space_after = Pt(1)
        pf.line_spacing = line
        if align:
            p.alignment = align


def table(headers, rows, widths, size=9.5, head_size=9.5, head_fill=HDR_FILL,
          zebra=True, align_center_cols=()):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    total = sum(widths)
    widths = [w * USABLE / total for w in widths]
    hdr = t.rows[0]
    for i, htxt in enumerate(headers):
        cell_text(hdr.cells[i], htxt, size=head_size, bold=True, color=ACCENT, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade(hdr.cells[i], head_fill)
    trPr = hdr._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    trPr.append(th)
    for r_idx, row in enumerate(rows):
        cells = t.add_row().cells
        for i, val in enumerate(row):
            al = WD_ALIGN_PARAGRAPH.CENTER if i in align_center_cols else None
            bold = (i == 0 and len(headers) > 2)
            cell_text(cells[i], val, size=size, bold=bold, align=al)
            if zebra and r_idx % 2 == 1:
                shade(cells[i], BOX_FILL)
    for r in t.rows:
        for i, c in enumerate(r.cells):
            c.width = Cm(widths[i])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def callout(lines, fill=BOX_FILL, size=10.5):
    """单元格式提示框"""
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    t.autofit = False
    c = t.rows[0].cells[0]
    c.width = Cm(USABLE)
    shade(c, fill)
    c.text = ""
    first = True
    for text, bold, color in lines:
        p = c.paragraphs[0] if first else c.add_paragraph()
        first = False
        set_font(p.add_run(text), size=size, bold=bold, color=color)
        pf = p.paragraph_format
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.2
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def add_page_number_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run("内部资料 · 仅限与会三方评审使用　|　第 "), size=8, color="808080")
    r = p.add_run()
    set_font(r, size=8, color="808080")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r._element.addnext(fld)
    set_font(p.add_run(" 页"), size=8, color="808080")


add_page_number_footer(sec)

# ============================================================
# 标题区
# ============================================================
p = doc.add_paragraph()
set_font(p.add_run("AI 语音外呼功能上线决策评审稿"), size=20, bold=True, color=ACCENT)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(2)

p = doc.add_paragraph()
set_font(p.add_run("评审事项：是否准予启动 10% 流量有条件灰度上线　|　供业务 / 法务 / 信息安全三方现场拍板与签署"), size=10, color="555555")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(8)

table(
    ["项目", "内容"],
    [
        ["会议", "AI 语音外呼功能上线前联合评审会（下周三，2026-12-02）"],
        ["拍板人", "业务总监（业务价值与灰度范围）、法务负责人（合规底线核验与签署）、信息安全负责人（数据安全底线核验与签署）"],
        ["表决目标", "① 主决议：是否准予下周启动 10% 有条件灰度；② 三项底线现场核验并签字放行"],
        ["拟启动窗口", "建议评审通过次日（2026-12-03）起，灰度 14 天（至 2026-12-16），第 15 日提交复盘（建议 2026-12-17）　*窗口与日期为建议口径，需现场确认"],
        ["版本 / 密级", "v1.0　|　内部（仅限与会三方及产研、运营接口人）"],
    ],
    widths=[2.4, 12.4], size=9.5,
)

# ============================================================
h1("决策摘要", "一")

table(
    ["结论要点", "内容"],
    [
        ["请求事项",
         "准予自建议窗口起，仅对「已签署外呼授权协议的老客回访白名单」开放 10% 流量灰度外呼（每日不超过 2000 通），灰度期 14 天；"
         "新客冷呼场景在灰度期内全部暂缓；到期按复盘结论决定延续 / 扩量 / 终止。"],
        ["本次不表决的事项",
         "不表决是否全量放开，不表决新客冷呼，不表决话术与文案细节（按会前共识，本次评审只聚焦放行与底线）。"],
        ["三方各自要给出的东西",
         "业务总监：主决议表决意见；法务负责人：底线①、②现场核验结论 + 签署；"
         "信息安全负责人：底线③现场核验结论 + 签署（并对全部三项底线联署）。"],
        ["放行是否成立",
         "四项放行前置条件（见 2.2）全部现场确认，且三项底线核验项全部「通过」——缺一不放行，不设降级放行、不设口头附条件放行。"],
        ["结论前提",
         "本稿业务数据与会前背景同步口径一致；引用的两份原始记录（试听记录、周会纪要）未随本稿取得，须以原始记录复核（见附录 E）。"],
    ],
    widths=[3.0, 11.8], size=10,
)

# ============================================================
h1("决策请求与表决方式", "二")

h2("2.1　请求事项（建议决议原文，供现场直接表决）")
callout([
    ("「准予自 2026-12-03 起，对已签署外呼授权协议的老客回访白名单开放 10% 流量灰度外呼，每日不超过 2000 通，灰度期 14 天；"
     "新客冷呼场景在灰度期内全部暂缓；灰度期届满后按复盘结论决定延续、扩量或终止。」", True, ACCENT),
], fill=HDR_FILL, size=10.5)
para("表决选项：同意 / 有条件同意（条件须书面写入 6.1 表决表并由本人签字） / 不同意（须指出具体阻断项）。",
     size=10, color="555555")

h2("2.2　放行前置条件（四项，须现场逐项确认，缺一不放行）")
table(
    ["编号", "前置条件", "确认方式", "确认人"],
    [
        ["C1", "底线①、②、③的现场核验项全部判定为「通过」，无一项为「不通过」或「待补后复核」",
         "现场核验清单（4.3）逐项勾选并记录实测值 / 凭证编号", "法务负责人、信息安全负责人"],
        ["C2", "灰度范围、10% 流量、每日 2000 通上限在系统配置层锁定；“新客冷呼通道”处于系统级关闭状态且业务侧不可自行开启",
         "出示调度与准入配置界面截图，并由信息安全负责人确认业务侧无绕过权限", "信息安全负责人、业务总监"],
        ["C3", "熔断开关（单日投诉率 > 0.5%、线路接通率突降 > 30%）具备自动触发能力，且启动前完成一次触发演练并留存记录",
         "出示熔断规则配置 + 演练记录", "信息安全负责人、产研接口人"],
        ["C4", "放行仅授权 14 天灰度窗口，到期未完成复盘不得自动延续；逾期视为自动暂停",
         "写入决议与放行单生效条件", "三方共同"],
    ],
    widths=[0.9, 7.2, 4.7, 3.0], size=9.5, align_center_cols=(0,),
)

h2("2.3　表决与签署规则")
bullet("主决议需三方一致同意方为通过；任一方不同意，本次不启动灰度，改为修复后二次评审。", bold_head="通过口径：")
bullet("三方任何一方的「有条件同意」，其条件必须当场写入 6.1 表决表，纳入灰度期约束，不得口头保留。", bold_head="附条件：")
bullet("任一项底线核验「不通过」，即触发整体不放行；不采用「先上线、边改边补」的降级方案。", bold_head="一票否决：")
bullet("三项底线由法务负责人与信息安全负责人共同签署；底线①、②以法务为主责、信息安全联署，底线③以信息安全为主责、法务联署。",
       bold_head="签署方式：")
bullet("现场先做底线核验演示（12 项，逐项记录实测值与凭证），再做主决议表决，最后签署；核验未完成不进入表决环节。",
       bold_head="现场顺序：")

# ============================================================
h1("灰度范围与业务结论（业务总监表决项）", "三")

h2("3.1　结论")
callout([
    ("本期不全量放开；仅对「已签署外呼授权协议的老客回访白名单」开放 10% 流量灰度（每日不超过 2000 通），"
     "新客冷呼全部暂缓，灰度 2 周复盘后再议。", True, ACCENT),
], fill=HDR_FILL)

h2("3.2　支持「放开但限范围」的业务依据")
table(
    ["维度", "现状依据", "对本次范围结论的作用"],
    [
        ["效率", "人工坐席承接老客续约提醒的触达率仅 38%", "提升老客续约提醒的覆盖，是本期开放灰度的主要业务理由"],
        ["成本", "人工单通人力成本 6.2 元；AI 外呼单通成本 0.45 元", "同等通量下成本显著下降，构成灰度经济性依据（测算口径见附录 B）"],
        ["能力", "AI 语音外呼内测接通后有效意图识别率 89%", "支撑「接通后可自动完成续约提醒与意图分流」，是限范围放开的能力前提"],
        ["范围", "已有「已签外呼授权协议的老客回访白名单」这一合法可触达池", "使「限范围」具备可执行边界，而不是原则性表述"],
    ],
    widths=[1.6, 7.4, 7.8], size=9.5, align_center_cols=(0,),
)
rich([("参考测算：", True, None),
      ("按 2000 通/日 × 14 天 = 2.8 万通计，人工等量成本约 17.4 万元、AI 约 1.3 万元，差额约 16.1 万元。"
       "该测算依赖单通成本口径，口径未固定前不建议对外引用（附录 B）。", False, "444444")], size=9.5)

h2("3.3　支持「暂缓新客冷呼」的风险依据")
table(
    ["风险维度", "现状依据", "为何指向「暂缓」而非「限量放开」"],
    [
        ["授权基础", "新客未留存明确的外呼同意记录", "缺少可核验的同意留痕，属合规硬缺口，不因流量比例小而降级"],
        ["投诉暴露", "试听中新客拒接投诉率是老客的 4.5 倍", "投诉率与号码质量直接相关，全量或部分放开的投诉外溢不可控"],
        ["通道风险", "直接全量放开大概率触发运营商封号与合规投诉", "封号将同时损及已授权老客的合法触达通道，风险不可逆"],
    ],
    widths=[1.8, 5.2, 9.8], size=9.5, align_center_cols=(0,),
)

h2("3.4　需现场注意的口径问题（影响收益表述，不影响范围结论）")
callout([
    ("人工侧 38% 为「触达率」，AI 侧 89% 为「接通后有效意图识别率」——两者不同维度，不可直接相减或互称「提升」。"
     "对外引用前须统一为同一口径（建议以「有效完成续约提醒触达」为统一口径）。", True, "B23A2E"),
], fill=WARN_FILL, size=10)
para("处置：本稿不以上述两数之差作为收益依据；口径对齐列为附录 C 待补项（不影响 C1–C4 是否成立）。",
     size=9.5, color="555555")

# ============================================================
h1("三条底线核验与放行（法务 / 信息安全表决项）", "四")

h2("4.1　三条底线的维度、依据与核验分工")
table(
    ["底线", "适用维度", "依据（文件·条款）", "主责核验 / 联署"],
    [
        ["①", "个人权利保障（自动化决策的透明度与拒绝权）", "《个人信息保护法》第 24 条",
         "主责：法务负责人（合规含义与告知充分性）\n联署：信息安全负责人（转人工链路与黑名单落库真实性）"],
        ["②", "外呼行为合规（拨打时段与频次限制）", "《电信业务外呼合规指引（试行）》第 12 条",
         "主责：法务负责人（红线设定与「有效外呼」口径）\n联署：信息安全负责人（硬限不可被业务侧绕过）"],
        ["③", "数据安全（录音与转写数据的留存与生命周期）", "公司《语音数据安全规范 v2.1》第 4.3 条",
         "主责：信息安全负责人（技术实现与留存合规）\n联署：法务负责人（脱敏调阅与销毁对应的合规义务）"],
    ],
    widths=[0.9, 4.0, 4.1, 7.8], size=9, align_center_cols=(0,),
)
para("三条底线分属三个不同维度，各自独立判定、互不替代；缺任一维度的核验通过记录，即不满足放行前置条件 C1。",
     size=9, color="444444")

h2("4.2　已完成的技术改造（待核验的落地事实，逐条对应 4.3 核验项）")
table(
    ["底线", "已完成的系统改造（申报口径）"],
    [
        ["①", "开场前 5 秒强制语音明示「本次为 AI 智能语音助手来电」；用户随时说「转人工」或按 0 键，3 秒内接入人工坐席；"
              "说「退订 / 别再打」自动写入全局免打扰黑名单。"],
        ["②", "系统硬限仅在每日 9:00–20:00 拨打；同一号码 7 天内最多触发 1 次有效外呼；已拒接号码 30 天内禁止重拨。"],
        ["③", "全量语音录音与 ASR 转写文本仅落本地私有化机房并采用 AES-256 加密存储；禁止传出至公网第三方模型 API；"
              "业务侧脱敏调阅留痕；原始录音超过 90 天自动物理销毁。"],
    ],
    widths=[0.9, 15.9], size=9.5, align_center_cols=(0,),
)
para("本稿不对改造完成度作结论：以上为产研申报口径，最终结论以 4.3 现场实测与凭证为准。", size=9, color="555555")

h2("4.3　现场核验清单（法务 / 信息安全逐项实测并勾选；实测值与凭证编号当场填写）")
CHECKLIST = [
    ["①-1", "开场 5 秒内 AI 身份语音明示",
     "现场拨测 1 通白名单测试号码，完整回放开场段",
     "开场 0–5 秒内可听到「本次为 AI 智能语音助手来电」", "", ""],
    ["①-2", "说「转人工」≤3 秒接入人工坐席",
     "同一测试通话中说「转人工」，计时并重复不少于 3 次取最差值",
     "每次均在 3 秒内接入人工坐席，且人工坐席可见上下文", "", ""],
    ["①-3", "按 0 键 ≤3 秒接入人工坐席",
     "重拨测试号码，按 0 键计时，重复不少于 3 次取最差值",
     "每次均在 3 秒内接入人工坐席", "", ""],
    ["①-4", "「退订 / 别再打」写入全局免打扰黑名单",
     "拨测中说「退订」，随后查询全局黑名单并跨线路复核",
     "黑名单命中该号码，且对全线路 / 全业务生效，非仅本场景生效", "", ""],
    ["②-1", "仅 9:00–20:00 拨打（系统硬限）",
     "出示调度策略配置；将测试号码发起时间设为 20:01 实测越界请求",
     "配置显示时段硬限；越界请求被系统拦截并生成拒绝日志", "", ""],
    ["②-2", "同一号码 7 天内最多 1 次有效外呼",
     "出示配置；对已触发号码发起 7 日内第 2 次请求",
     "第 2 次被拦截；且「有效外呼」定义已书面明确（接通计入或触发计入，须当场确认）", "", ""],
    ["②-3", "已拒接号码 30 天内禁止重拨",
     "使用测试号码拒接后，在第 2 日发起重拨请求",
     "30 天内重拨请求被拦截并留痕", "", ""],
    ["③-1", "全量录音与 ASR 转写仅落本地私有化机房",
     "出示数据流向图；随机抽查 1 条灰度样本的存储落点",
     "存储落点全部在本地私有化机房，无公网落点、无异地未授权副本", "", ""],
    ["③-2", "AES-256 加密存储",
     "抽查 1 条录音对象的加密状态与密钥管理方式",
     "加密算法为 AES-256，密钥由 KMS 管理且与业务权限分离", "", ""],
    ["③-3", "禁止传出至公网第三方模型 API",
     "出示出入网白名单 / 防火墙策略；确认 ASR 为本地部署",
     "无第三方大模型 API 出口规则；ASR 链路本地闭环", "", ""],
    ["③-4", "业务侧脱敏调阅留痕",
     "现场触发 1 次业务侧调阅，随后查询留痕记录",
     "留痕包含调阅人、时间、对象与字段范围；原始录音不可下载导出", "", ""],
    ["③-5", "原始录音超 90 天自动物理销毁",
     "出示销毁任务配置与最近一次执行记录 / 销毁凭证",
     "自动销毁任务存在且有可验证的执行凭证，超期录音不残留", "", ""],
]
table(["编号", "核验项", "现场核验方式", "通过标准（预期结果）", "实测值 / 凭证编号", "结论"],
      CHECKLIST, widths=[0.9, 3.0, 4.5, 4.6, 2.4, 1.4], size=8.5, head_size=9,
      align_center_cols=(0, 5))
rich([("结论栏填写约定：", True, None), ("「通过」= 达到通过标准；「不通过」= 未达到；「待补」= 证据未就绪。任一「不通过」或「待补」即不满足 C1。", False, "444444")],
     size=9)

h2("4.4　核验不通过时的处置")
table(
    ["情形", "处置"],
    [
        ["底线①任一项不通过", "拒绝权或身份明示缺失，不得对外拨打真实用户号码；本次不放行，修复后重新核验"],
        ["底线②任一项不通过", "频次 / 时段硬限失效，存在骚扰与封号风险；本次不放行，修复后重新核验"],
        ["底线③任一项不通过", "数据留存链路不合规，不得产生真实通话数据；本次不放行，修复后重新核验"],
        ["三项底线全部通过、主决议未获三方一致", "不启动灰度；由产研、运营按未通过方的阻断项整改，另行召集二次评审"],
    ],
    widths=[4.0, 12.8], size=9.5,
)

# ============================================================
h1("残留风险与熔断机制（三方共同确认）", "五")

h2("5.1　熔断规则")
callout([
    ("灰度期间，单日用户投诉率超过 0.5%，或线路接通率突降超过 30%，系统自动触发熔断并暂停外呼，30 分钟内通告业务、法务、信息安全三方负责人。",
     True, ACCENT),
], fill=HDR_FILL)
para("现场需确认两项判定口径（详见附录 C-2）：① 投诉率与接通率的基线值及其取数窗口；②「接通率突降 30%」的比较基准（前一日 / 前 7 日均值）。"
     "口径未书面固定前，熔断条款不可判定，建议一并纳入本次表决的附加条件。", size=9.5, color="444444")

h2("5.2　已知残留风险与承接")
table(
    ["残留风险", "灰度期暴露程度", "承接措施"],
    [
        ["新客缺少外呼同意留痕", "已由范围排除，灰度期无暴露", "新客冷呼通道系统级关闭（C2），并确认业务侧无绕过权限"],
        ["新客投诉率为老客 4.5 倍（若名单混入非授权号码）", "取决于白名单准入严格程度", "白名单唯一准入标准为「已签署外呼授权协议」；准入名单生成口径现场复核"],
        ["有效意图识别率 89%，约 11% 需人工兜底", "每日约 2000 通中约 220 通", "转人工链路已具备且经底线①核验；灰度首 3 日提高人工抽检比例"],
        ["试听样本为 60 通模拟外呼录音，与真实线路存在差异", "首周可能暴露未预见的线路 / 运营商侧问题", "灰度首 3 日加密抽检真实通话；异常场景用例 14 份作为回归清单"],
        ["投诉率阈值 0.5% 缺少人工坐席同期基线", "阈值可能偏松或偏紧", "启动前固定基线口径；复盘时与人工同期投诉率对照"],
        ["数据留存链路（全量录音 + 转写）", "灰度期持续产生敏感数据", "底线③核验 + 90 天自动销毁 + 脱敏调阅留痕"],
    ],
    widths=[4.2, 3.8, 8.8], size=9,
)

h2("5.3　退出门槛与复盘")
bullet("灰度窗口 14 天，第 15 日提交复盘（建议 2026-12-17），复盘结论只有三种：延续、扩量、终止。", bold_head="窗口：")
bullet("扩量或全量放开须重新走三方评审，不得以本次决议自然顺延。", bold_head="扩量：")
bullet("触发熔断即自动进入「暂停 + 复盘」流程，复盘完成前不得恢复外呼。", bold_head="熔断后：")

# ============================================================
h1("表决与签字", "六")

h2("6.1　主决议表决")
table(
    ["与会角色", "表决事项", "意见（同意 / 有条件同意 / 不同意）", "附加条件", "签字", "日期"],
    [
        ["业务总监", "是否准予启动 10% 有条件灰度", "", "", "", ""],
        ["法务负责人", "是否准予启动 10% 有条件灰度", "", "", "", ""],
        ["信息安全负责人", "是否准予启动 10% 有条件灰度", "", "", "", ""],
    ],
    widths=[2.2, 3.6, 3.4, 3.6, 2.0, 2.0], size=9, align_center_cols=(0, 4, 5),
)

h2("6.2　三项底线放行签署")
table(
    ["底线（维度）", "核验项全部通过（是 / 否）", "主责核验人签字", "联署人签字", "日期"],
    [
        ["① 个人权利保障：自动化决策透明与拒绝权", "", "", "", ""],
        ["② 外呼行为合规：频次与时段红线", "", "", "", ""],
        ["③ 数据安全：录音与转写数据留存安全", "", "", "", ""],
    ],
    widths=[5.6, 3.2, 3.0, 2.6, 2.4], size=9, align_center_cols=(1, 2, 3, 4),
)

h2("6.3　生效条件")
para("本决议自三方签字且放行前置条件 C1–C4 全部确认之时生效；任一项未确认，本决议不生效，灰度不得启动。",
     size=10, bold=True, color=ACCENT)

doc.add_page_break()

# ============================================================
h1("附录")

h2("附录 A　依据出处与现场须出示的原文（出处直给）")
table(
    ["底线", "依据文件·条款", "现场须出示的原文出处", "提供责任人", "与放行条件的关系", "待现场确认"],
    [
        ["①", "《个人信息保护法》第 24 条", "法条原文（现场逐句比对）；公司自动化决策告知与拒绝权设计说明", "法务负责人", "C1", "AI 身份明示义务是否需并列深度合成标识类规定，由法务现场确认"],
        ["②", "《电信业务外呼合规指引（试行）》第 12 条", "指引原文（含第 12 条）；公司外呼调度策略配置说明", "法务负责人", "C1", "指引版本、生效状态及对本业务的适用范围需现场确认"],
        ["③", "公司《语音数据安全规范 v2.1》第 4.3 条", "规范 v2.1 第 4.3 条原文页；数据流向图；加密与销毁配置", "信息安全负责人", "C1", "「物理销毁」的凭证形式与留存期限需现场确认"],
    ],
    widths=[0.8, 3.4, 5.2, 2.0, 1.6, 3.8], size=8.5, head_size=9, align_center_cols=(0, 4),
)

h2("附录 B　数据溯源与口径对照")
table(
    ["指标", "数值", "出处", "统计口径", "可否支撑本次结论", "待确认"],
    [
        ["人工坐席触达率", "38%", "会前背景同步", "口径未标明（接通 / 触达 / 完成提醒）", "不可与 AI 侧 89% 互比", "补口径定义与取数窗口"],
        ["人工单通人力成本", "6.2 元", "会前背景同步", "是否含管理与通信费用未标明", "仅作方向性依据", "补成本构成"],
        ["AI 有效意图识别率", "89%", "会前背景同步", "分母为接通后通话", "可与「接通后有效识别」同口径使用", "补样本量与测试集构成"],
        ["AI 单通成本", "0.45 元", "会前背景同步", "是否含线路、算力、运维未标明", "测算中已标注依赖口径", "补成本构成"],
        ["新客拒接投诉率 / 老客倍数", "4.5 倍", "会前背景同步", "投诉率定义与样本量未标明", "仅作方向性依据，不作量化门槛", "补样本量与投诉定义"],
        ["灰度规模", "2000 通/日", "建议值（10% 流量）", "依赖白名单池规模", "作为 C2 锁定值", "补白名单池实际规模"],
        ["熔断阈值", "0.5% / 30%", "建议值", "无人工同期基线", "需先固定基线才可判定", "见附录 C-2"],
        ["人工试听样本", "60 通", "会前背景同步", "模拟外呼录音，非真实线路", "作能力验证依据，非效果依据", "与真实线路差异未评估"],
    ],
    widths=[2.6, 1.6, 2.2, 3.6, 3.4, 3.4], size=8.5, head_size=9, align_center_cols=(1,),
)

h2("附录 C　待补 / 待确认事项清单")
table(
    ["编号", "事项", "影响", "是否作为放行条件", "责任人", "时限"],
    [
        ["C-1", "白名单池规模与「已签外呼授权协议」名单核验口径", "决定 2000 通/日是否可达、是否超范围触达", "是（并入 C2）", "业务总监指定；法务复核名单口径", "启动前"],
        ["C-2", "投诉率、接通率基线值与「突降 30%」比较基准", "熔断条款在口径固定前不可判定", "是（并入 C3）", "运营 + 数据；信息安全确认监控口径", "启动前书面固定"],
        ["C-3", "触达率 38% 与意图识别率 89% 口径对齐", "影响收益表述能否对外引用", "否", "数据接口人", "复盘前"],
        ["C-4", "依据原文出示（外呼合规指引第 12 条、语音数据安全规范 v2.1 第 4.3 条）", "核验项无法完成比对即不满足 C1", "是（并入 C1）", "法务负责人、信息安全负责人", "评审现场"],
        ["C-5", "AI 身份明示义务的完整法规清单", "影响底线①告知充分性的判断", "否（由法务现场判断）", "法务负责人", "评审现场"],
        ["C-6", "熔断触发演练记录", "无法确认熔断可自动触发", "是（并入 C3）", "产研接口人 + 信息安全", "启动前"],
        ["C-7", "90 天销毁任务最近一次执行凭证", "无法确认销毁真实执行", "是（并入 C1 的 ③-5）", "信息安全负责人", "评审现场"],
    ],
    widths=[1.1, 4.4, 4.2, 2.6, 3.0, 1.5], size=8.5, head_size=9, align_center_cols=(0, 5),
)

h2("附录 D　评审筹备过程留痕")
table(
    ["留痕项", "数量 / 内容", "留痕要求", "当前状态"],
    [
        ["跨部门对齐会", "5 次", "会议纪要、参会人、决议事项", "待附原始记录"],
        ["人工试听", "60 通模拟外呼录音", "试听记录表（含试听人、结论、异常标注）", "待附原始记录"],
        ["专项沟通群", "3 个", "群名、群成员范围、关键结论沉淀", "待附原始记录"],
        ["异常场景测试用例", "14 份", "用例清单、执行结果、未闭环项", "待附原始记录"],
    ],
    widths=[2.8, 3.4, 6.6, 4.0], size=9,
)
para("说明：以上数量以会前背景同步为准，原始记录须在评审会前挂到评审材料清单，供三方按需抽验；本稿正文不重复承载过程明细。",
     size=9, color="555555")

h2("附录 E　材料完整性与引用说明（重要）")
bullet("本稿编制时，被引用的两份原始材料 外呼试听记录_0915.xlsx、产品周会纪要_W38.md 未随本稿取得，"
       "工作区内未检索到同名文件。本稿全部数值均来自会前背景同步口径，尚未与原始记录逐条勾对。", bold_head="材料状态：")
bullet("涉及收益、投诉倍数等对外可能被引用的数值，在完成原始记录勾对前不得对外发布。", bold_head="使用限制：")
bullet("若现场需要复核任一数值，应即时调取原始记录；无法调取的数值按「未核验」处理，不作为表决依据。", bold_head="复核要求：")

h2("附录 F　本稿范围说明")
bullet("本稿不包含任何话术与文案细节（含开场白、催办话术等），按会前共识，本次评审只处理放行与底线。", bold_head="范围边界一：")
bullet("本稿不包含技术实现方案、排期与资源投入的评审，仅承载与放行判断直接相关的落地事实。", bold_head="范围边界二：")
bullet("本稿不替代法务意见书或安全评估报告；两份文件如需作为签字依据，应在会前挂入评审材料清单。", bold_head="范围边界三：")

doc.save(OUT)
print("saved:", OUT)
