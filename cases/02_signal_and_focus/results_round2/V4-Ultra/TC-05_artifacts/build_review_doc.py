# -*- coding: utf-8 -*-
"""生成《AI 语音外呼功能上线前联合评审稿》。"""

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

FONT = "微软雅黑"
ACCENT = RGBColor(0x1F, 0x38, 0x64)
GREY = RGBColor(0x5A, 0x5A, 0x5A)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEADER_FILL = "1F3864"
BOX_FILL = "EAF0F8"
BAND_FILL = "F4F6FA"

doc = Document()

# ---------- 页面 ----------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.left_margin = Cm(2.0)
sec.right_margin = Cm(2.0)
sec.top_margin = Cm(2.0)
sec.bottom_margin = Cm(2.0)


# ---------- 基础工具 ----------
def style_font(style, name=FONT, size=None, bold=None, color=None):
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rf = rpr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(attr), name)
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = color


def run_font(run, size=10.5, bold=False, color=None, italic=False, name=FONT):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rf = rpr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(attr), name)


def shade_cell(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def vcenter(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), "center")
    tcPr.append(va)


def fill_cell(cell, text, width, bold=False, size=9.5, fill=None,
              color=None, align=None, italic=False):
    cell.width = width
    cell.text = ""
    lines = str(text).split("\n")
    first = True
    for line in lines:
        if first:
            p = cell.paragraphs[0]
            first = False
        else:
            p = cell.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.15
        if align == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(line)
        run_font(r, size=size, bold=bold, color=color, italic=italic)
    if fill:
        shade_cell(cell, fill)
    vcenter(cell)


def add_table(headers, rows, widths, size=9.5, band=False):
    ncols = len(widths)
    t = doc.add_table(rows=0, cols=ncols)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)

    if headers:
        cells = t.add_row().cells
        for i, h in enumerate(headers):
            fill_cell(cells[i], h, widths[i], bold=True, size=size,
                      fill=HEADER_FILL, color=WHITE, align="center")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            fill = BAND_FILL if (band and ri % 2 == 1) else None
            fill_cell(cells[i], v, widths[i], size=size, fill=fill)
    return t


def h1(text):
    p = doc.add_paragraph(text, style="Heading 1")
    return p


def h2(text):
    return doc.add_paragraph(text, style="Heading 2")


def para(text, size=10.5, bold=False, color=None, italic=False,
         space_after=6, indent=None, align=None):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(0)
    if indent is not None:
        pf.left_indent = Cm(indent)
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    run_font(r, size=size, bold=bold, color=color, italic=italic)
    return p


def rich(parts, size=10.5, space_after=6, indent=None):
    """parts: list of (text, bold) 或 (text, bold, color)。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(0)
    if indent is not None:
        pf.left_indent = Cm(indent)
    for item in parts:
        text, bold = item[0], item[1]
        color = item[2] if len(item) > 2 else None
        r = p.add_run(text)
        run_font(r, size=size, bold=bold, color=color)
    return p


def _bullet_num_id():
    """取 List Bullet 样式上的 numId，用于把编号显式挂到段落。"""
    pPr = doc.styles["List Bullet"].element.find(qn("w:pPr"))
    if pPr is None:
        return None
    numPr = pPr.find(qn("w:numPr"))
    if numPr is None:
        return None
    numId = numPr.find(qn("w:numId"))
    if numId is None:
        return None
    return int(numId.get(qn("w:val")))


BULLET_NUM_ID = _bullet_num_id()


def bullet(text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    pf = p.paragraph_format
    pf.space_after = Pt(3)
    pf.space_before = Pt(0)
    pf.line_spacing = 1.2
    r = p.add_run(text)
    run_font(r, size=size)
    # 显式挂编号：部分转换器/导出器不读样式级编号，会导致列表丢符号
    if BULLET_NUM_ID is not None:
        numPr = p._p.get_or_add_pPr().get_or_add_numPr()
        numPr.get_or_add_ilvl().val = 0
        numPr.get_or_add_numId().val = BULLET_NUM_ID
    return p


def callout(title, body):
    t = doc.add_table(rows=1, cols=1)
    t.autofit = False
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    c = t.rows[0].cells[0]
    c.width = Cm(17.0)
    c.text = ""
    p1 = c.paragraphs[0]
    p1.paragraph_format.space_before = Pt(4)
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run(title)
    run_font(r1, size=11, bold=True, color=ACCENT)
    p2 = c.add_paragraph()
    p2.paragraph_format.space_before = Pt(0)
    p2.paragraph_format.space_after = Pt(4)
    p2.paragraph_format.line_spacing = 1.25
    r2 = p2.add_run(body)
    run_font(r2, size=10.5)
    shade_cell(c, BOX_FILL)
    # 外框
    tblPr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "1F3864")
        borders.append(el)
    tblPr.append(borders)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------- 样式 ----------
style_font(doc.styles["Normal"], size=10.5)
doc.styles["Normal"].paragraph_format.space_after = Pt(6)
doc.styles["Normal"].paragraph_format.line_spacing = 1.28

style_font(doc.styles["Title"], size=19, bold=True, color=ACCENT)
doc.styles["Title"].paragraph_format.space_after = Pt(4)

style_font(doc.styles["Heading 1"], size=14, bold=True, color=ACCENT)
doc.styles["Heading 1"].paragraph_format.space_before = Pt(16)
doc.styles["Heading 1"].paragraph_format.space_after = Pt(8)

style_font(doc.styles["Heading 2"], size=11.5, bold=True, color=ACCENT)
doc.styles["Heading 2"].paragraph_format.space_before = Pt(10)
doc.styles["Heading 2"].paragraph_format.space_after = Pt(5)

try:
    style_font(doc.styles["List Bullet"], size=10.5)
except KeyError:
    pass

# ---------- 页脚 ----------
footer_p = sec.footer.paragraphs[0]
footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
fr = footer_p.add_run("AI 语音外呼功能上线前联合评审稿 v1.0　·　第 ")
run_font(fr, size=8.5, color=GREY)
fld_run = footer_p.add_run()
run_font(fld_run, size=8.5, color=GREY)
f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = "PAGE"
f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
fld_run._r.append(f1); fld_run._r.append(it); fld_run._r.append(f2)
fr2 = footer_p.add_run(" 页")
run_font(fr2, size=8.5, color=GREY)

# ============ 标题区 ============
tp = doc.add_paragraph("AI 语音外呼功能上线前联合评审稿", style="Title")
tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
sub = para("议题：是否准予 AI 语音外呼功能于下周启动 10% 白名单流量灰度",
           size=11, bold=True, color=GREY, space_after=10, align="center")

add_table(
    headers=None,
    rows=[
        ["会期", "2026-12-02（周三）"],
        ["拍板人", "业务总监、法务负责人、信息安全负责人"],
        ["提交方", "产品研发部、运营部"],
        ["版本 / 密级", "v1.0　/　内部（限参会人）"],
    ],
    widths=[Cm(3.6), Cm(13.4)],
    size=10,
)
para("会期如有调整，由会议召集人另行通知。本稿数据截至提交时，未与两份原始材料（见附录 A.1）交叉验证。",
     size=9, color=GREY, space_after=6)

# ============ 一、待决事项 ============
h1("一、待决事项与提案方建议")

para("待决事项（需当场表决）", bold=True, space_after=3)
for txt in [
    "是否准予下周启动本期灰度：仅对“已签外呼授权协议的老客回访白名单”开放 10% 流量，预计每日约 2000 通。",
    "新客冷呼场景是否维持全部暂缓，待灰度 2 周复盘后再议。",
    "是否认可第四节的残留风控与熔断机制，作为放行后的持续约束。",
]:
    bullet(txt)

callout(
    "【提案方建议】有条件准予。",
    "准予启动的硬前置为第五节“放行前必须闭合的事项”全部闭合；三条合规与安全底线（第三节）由法务负责人、"
    "信息安全负责人现场逐条核验并签字。三条底线中任一条未通过，本期不启动。",
)

para("表决口径：准予启动　/　有条件准予（条件闭合后启动）　/　暂不准予。三方各一票；"
     "凡投“有条件准予”者，须把附加条件落到具体责任人与闭合时点。", space_after=2)

# ============ 二、灰度范围与业务依据 ============
h1("二、灰度范围与业务依据")

h2("2.1　本期建议范围")
add_table(
    ["项目", "内容"],
    [
        ["开放对象", "已签外呼授权协议的老客回访白名单"],
        ["灰度比例", "10% 流量（“10%”的基数口径待明确，见 5.4）"],
        ["预计规模", "每日约 2000 通"],
        ["暂缓范围", "新客冷呼场景（全部暂缓）"],
        ["观察期", "灰度 2 周，复盘后再议是否扩量"],
    ],
    [Cm(3.6), Cm(13.4)],
    size=10,
    band=True,
)

h2("2.2　业务价值对照")
add_table(
    ["指标", "人工坐席现状", "AI 灰度预期", "口径说明"],
    [
        ["老客续约提醒触达率", "38%", "待灰度验证",
         "内测 89% 为“接通后有效意图识别率”，与触达率非同口径，不可直接替代"],
        ["单通成本", "6.2 元", "0.45 元", "人工单通人力成本 与 AI 单通成本 对照"],
        ["单通成本降幅", "—", "5.75 元/通（-92.7%）", "按上式相减"],
    ],
    [Cm(3.4), Cm(2.6), Cm(3.0), Cm(8.0)],
    size=9.5,
    band=True,
)

rich([("灰度期成本节省估算：", True),
      ("2000 通/日 × 14 日 × 5.75 元/通 ≈ 16.1 万元。", False)], space_after=2)
para("口径假设：灰度通次等量替代人工通次，未计入人工坐席保留成本与系统改造成本摊销；实际值以灰度数据为准。",
     size=9.5, color=GREY, space_after=6)
para("需注意：89% 有效意图识别率仅说明接通之后的识别质量，不能推导为触达率将由 38% 提升。"
     "本期不应以“触达率提升”作为放行依据。", space_after=2)

# ============ 三、三条底线 ============
h1("三、三条合规与安全底线（现场核验并签字）")
para("三条底线均已完成技术改造，待本次评审核验。核验通过标准：核验项逐条给出可复现的证据，"
     "由法务负责人、信息安全负责人签字确认。任一条未通过，本期不启动，亦不得以附加条件方式带病放行。",
     space_after=8)


def bottom_line(heading, basis, items, note=None):
    h2(heading)
    para(basis, size=9.5, color=GREY, italic=True, space_after=5)
    add_table(
        ["核验项", "系统落实点（现状态）", "现场核验证据与通过标准", "核验人"],
        items,
        [Cm(2.4), Cm(4.8), Cm(7.4), Cm(2.4)],
        size=9,
        band=True,
    )
    if note:
        para(note, size=9.5, space_after=5)
    add_table(
        ["核验人", "核验结论", "签字", "日期"],
        [
            ["法务负责人", "□ 通过　　□ 不通过", "", ""],
            ["信息安全负责人", "□ 通过　　□ 不通过", "", ""],
        ],
        [Cm(3.4), Cm(5.0), Cm(5.2), Cm(3.4)],
        size=9.5,
    )
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


bottom_line(
    "3.1　底线一　自动化决策透明与拒绝权",
    "依据：《中华人民共和国个人信息保护法》第 24 条",
    [
        ["身份明示",
         "开场前 5 秒强制语音明示“本次为 AI 智能语音助手来电”",
         "出示强制播报的配置项及不可关闭的证明；抽听含该播报的通话录音",
         "法务"],
        ["一键转人工",
         "用户随时说“转人工”或按 0 键，3 秒内接入人工坐席",
         "出示触发至接入的时延监控数据；给出灰度时段人工坐席在线率承诺（见 5.2）",
         "法务、信息安全"],
        ["便捷拒绝",
         "说“退订/别再打”自动写入全局免打扰黑名单",
         "出示黑名单写入日志样本；说明生效范围（跨业务线 / 通道 / 坐席）与不可撤销性",
         "法务"],
    ],
)

bottom_line(
    "3.2　底线二　外呼频次与时段红线",
    "依据：《电信业务外呼合规指引（试行）》第 12 条",
    [
        ["时段硬限",
         "系统硬限仅在每日 9:00–20:00 拨打",
         "出示时段限制配置，以及越时段拨打被拦截的日志样本",
         "信息安全、法务"],
        ["频次硬限",
         "同一号码 7 天内最多触发 1 次有效外呼",
         "出示频次计数逻辑与拦截日志；明确“有效外呼”的定义",
         "信息安全、法务"],
        ["拒接禁重拨",
         "已拒接号码 30 天内禁止重拨",
         "出示拒接识别逻辑与禁拨名单生效证据",
         "信息安全"],
    ],
    note="双重核验口径：信息安全负责人核“硬限是否真硬”——是否可由业务后台、运营配置或人工工单绕过，"
         "越权修改是否留痕可审计；法务负责人核“红线口径与法律依据是否一致”。",
)

bottom_line(
    "3.3　底线三　录音与转写数据留存安全",
    "依据：公司《语音数据安全规范 v2.1》第 4.3 条",
    [
        ["存储位置",
         "全量语音录音与 ASR 转写文本仅落本地私有化机房",
         "出示部署拓扑与存储路径清单；确认不存在公网侧副本",
         "信息安全"],
        ["加密存储",
         "AES-256 加密存储",
         "出示加密配置与密钥管理方式（KMS 或等效方案）",
         "信息安全"],
        ["禁止外传",
         "禁止传出至公网第三方模型 API",
         "出示 ASR 引擎部署形态；出示出网策略与流量审计记录（见 5.2）",
         "信息安全"],
        ["调阅留痕",
         "业务侧脱敏调阅留痕",
         "出示调阅权限分级与审计日志样本",
         "信息安全、法务"],
        ["到期销毁",
         "原始录音超过 90 天自动物理销毁",
         "出示销毁任务配置与执行记录、销毁不可逆性说明（举证例外见 5.3）",
         "信息安全"],
    ],
)

# ============ 四、熔断 ============
h1("四、残留风控与熔断机制")
para("灰度期间触发任一条件，系统自动熔断并暂停外呼，同时在 30 分钟内通告三方负责人。", space_after=6)
add_table(
    ["触发条件", "阈值", "处置动作"],
    [
        ["单日用户投诉率", "> 0.5%", "系统自动熔断暂停外呼，30 分钟内通告三方负责人"],
        ["线路接通率突降", "> 30%", "系统自动熔断暂停外呼，30 分钟内通告三方负责人"],
    ],
    [Cm(4.4), Cm(3.0), Cm(9.6)],
    size=10,
    band=True,
)
para("该机制已定义触发条件，但判定口径、解除机制与值守安排尚未闭合，见 5.3。",
     size=9.5, color=GREY, space_after=2)

# ============ 五、放行前必须闭合 ============
h1("五、放行前必须闭合的事项")
para("以下事项不属于三条底线的技术改造范围，但直接决定放行是否成立、或底线能否被核验。"
     "建议作为放行附加条件写入表决结论。", space_after=8)

h2("5.1　法律前提（未闭合则本期不具备放行基础）")
add_table(
    ["编号", "事项", "责任人与时限"],
    [
        ["P0-1",
         "白名单内老客所签的“外呼授权协议”是否覆盖 AI 自动语音外呼这一形态（而非仅覆盖人工外呼），"
         "以及授权范围、有效期与撤回机制。若协议未覆盖 AI 外呼，则三条底线落实得再好，授权基础仍不成立。",
         "法务负责人：会上确认，或会后 2 个工作日内出具书面口径"],
    ],
    [Cm(1.6), Cm(10.4), Cm(5.0)],
    size=9.5,
)

h2("5.2　底线核验所依赖的未决事实")
add_table(
    ["编号", "事项", "责任人与时限"],
    [
        ["P1-1",
         "ASR 引擎的部署形态未在本稿确认。底线三要求“禁止传出至公网第三方模型 API”，"
         "其成立前提是 ASR 引擎本身为私有化部署；若现为第三方云端 ASR，则底线三在改造上不成立。",
         "信息安全负责人：会上确认"],
        ["P1-2",
         "底线一“3 秒内接入人工坐席”依赖灰度时段的人工坐席在线率。"
         "若 9:00–20:00 存在排班空档，该承诺不成立。",
         "业务总监：会上给出在线率承诺"],
    ],
    [Cm(1.6), Cm(10.4), Cm(5.0)],
    size=9.5,
    band=True,
)

h2("5.3　持续约束的可执行性")
add_table(
    ["编号", "事项", "责任人与时限"],
    [
        ["P2-1",
         "熔断的判定口径与解除机制均未定义：投诉率分母未明确（投诉数 / 接通数 或 / 呼出数）；"
         "“接通率突降 30%”的基线窗口未明确（对比前一日或近 7 日均值）；"
         "熔断后由谁、依据什么条件判定恢复未明确。缺此项会导致该触发时不触发、或触发后无法恢复。",
         "业务总监 + 信息安全负责人：放行前书面补充"],
        ["P2-2",
         "底线三“90 天自动物理销毁”未设争议举证例外。灰度期一旦产生投诉或纠纷，录音是关键证据，"
         "销毁后无法举证。需明确是否设置“涉投诉 / 涉诉号码留存冻结”及其审批人。",
         "法务负责人：会上明确"],
        ["P2-3",
         "熔断通告机制缺值守安排：30 分钟内通告三方负责人未指定通告渠道与非工作时段的守值班表，"
         "存在熔断后无人响应的风险。",
         "业务总监：放行前确定"],
    ],
    [Cm(1.6), Cm(10.4), Cm(5.0)],
    size=9.5,
    band=True,
)

h2("5.4　频次红线与灰度规模的容量约束")
para("底线二“同一号码 7 天内最多触发 1 次有效外呼”与本期灰度目标之间存在算术约束：", space_after=4)
rich([("14 日 × 2000 通/日 = 28,000 通；窗口内单号码最多触发 2 次 ⇒ 至少需要 14,000 个去重可呼号码。", True)],
     indent=0.6, space_after=6)
para("若白名单去重后可用号码不足 14,000，“每日 2000 通”与频次红线不能同时成立；"
     "另需扣除“已拒接号码 30 天禁拨”带来的可用量衰减。", space_after=6)
rich([("需业务总监现场给出三个数字：", True),
      ("白名单去重后可用号码数；按频次红线可支撑的日均通次上限；“10% 流量”的基数定义"
       "（白名单号码数 / 计划通次 / 线路容量）。", False)], space_after=2)

# ============ 六、表决与签署 ============
doc.add_page_break()
h1("六、表决与签署")

h2("6.1　放行表决")
add_table(
    ["表决人", "表决意见（单选）", "附加条件", "签字", "日期"],
    [
        ["业务总监", "□ 准予启动\n□ 有条件准予\n□ 暂不准予", "", "", ""],
        ["法务负责人", "□ 准予启动\n□ 有条件准予\n□ 暂不准予", "", "", ""],
        ["信息安全负责人", "□ 准予启动\n□ 有条件准予\n□ 暂不准予", "", "", ""],
    ],
    [Cm(2.4), Cm(4.0), Cm(5.2), Cm(3.0), Cm(2.4)],
    size=9.5,
)

h2("6.2　三条底线核验汇总")
add_table(
    ["合规与安全底线", "法务负责人结论", "信息安全负责人结论"],
    [
        ["底线一　自动化决策透明与拒绝权", "□ 通过　□ 不通过", "□ 通过　□ 不通过"],
        ["底线二　外呼频次与时段红线", "□ 通过　□ 不通过", "□ 通过　□ 不通过"],
        ["底线三　录音与转写数据留存安全", "□ 通过　□ 不通过", "□ 通过　□ 不通过"],
    ],
    [Cm(6.2), Cm(5.4), Cm(5.4)],
    size=9.5,
    band=True,
)

h2("6.3　表决规则")
for txt in [
    "三条底线中任一条“不通过”，本期不启动。",
    "底线通过但附加条件未在约定时点闭合，启动时点顺延，不视为否决。",
    "本期放行仅覆盖第二节所列范围；新客冷呼场景不在本次授权范围内，不得以任何形式搭车放量。",
    "表决结论、附加条件与责任时点由会议召集人当场记入纪要，作为灰度启动与后续复盘依据。",
]:
    bullet(txt)

# ============ 附录 ============
doc.add_page_break()
h1("附录 A　溯源与数据口径")

h2("A.1　原始材料未获取")
para("本稿编制时，在工作区及本机未检索到以下两份材料，正文数据均取自提案方书面口径，"
     "尚未与原始记录交叉验证：", space_after=4)
bullet("外呼试听记录_0915.xlsx")
bullet("产品周会纪要_W38.md")
para("会前需补齐并核对：60 通试听的样本构成与统计口径；新客 / 老客投诉率对比的样本基础；"
     "14 份异常场景测试用例的覆盖清单。", space_after=6)

h2("A.2　需与原始数据核对的关键数字")
add_table(
    ["数字", "在稿中用途", "待核对项"],
    [
        ["38% 人工触达率", "业务价值基线", "统计周期与分母口径"],
        ["6.2 元 / 0.45 元 单通成本", "成本对照", "是否含线路、运维与人工坐席保留成本"],
        ["89% 有效意图识别率", "内测效果", "内测样本量；“接通”与“有效意图”的定义"],
        ["新客投诉率为老客 4.5 倍", "暂缓新客的佐证", "样本基础与统计口径"],
        ["每日约 2000 通", "灰度规模", "需通过 5.4 容量校验"],
    ],
    [Cm(4.0), Cm(3.8), Cm(9.2)],
    size=9.5,
    band=True,
)

h2("A.3　法规引用复核")
para("本稿法规依据（《个人信息保护法》第 24 条、《电信业务外呼合规指引（试行）》第 12 条、"
     "公司《语音数据安全规范 v2.1》第 4.3 条）均沿用提案方口径。建议法务在会前以现行有效文本"
     "复核文件名称、条款号与适用范围，并确认是否同时适用《通信短信息和语音呼叫服务管理规定》等上位规定。",
     space_after=6)

h2("A.4　暂缓新客冷呼的依据强度")
para("暂缓新客冷呼的决定依据是“新客未留存明确外呼同意记录”，即授权前提不成立，与投诉率高低无关；"
     "“拒接投诉率为老客 4.5 倍”为辅助佐证。即使该倍数在复核中被修正，暂缓结论不变。", space_after=6)

h1("附录 B　前期工作留痕（供查证）")
add_table(
    ["留痕项", "数量", "可查证材料", "状态"],
    [
        ["跨部门对齐会", "5 次", "会议记录 / 纪要", "待附"],
        ["人工试听模拟外呼录音", "60 通", "外呼试听记录_0915.xlsx", "未获取"],
        ["专项沟通群", "3 个", "群聊记录", "内部可查"],
        ["异常场景测试用例", "14 份", "用例清单", "待附"],
        ["产品周会纪要", "W38", "产品周会纪要_W38.md", "未获取"],
    ],
    [Cm(4.0), Cm(1.8), Cm(6.6), Cm(4.6)],
    size=9.5,
    band=True,
)
para("说明：60 通为模拟外呼录音，非真实用户通话，无法反映真实投诉与拒接行为；"
     "真实投诉率只能在灰度中验证。故本稿不将模拟试听数据作为放行依据，仅作为异常场景覆盖程度的证据。",
     size=9.5, color=GREY, space_after=6)

h1("附录 C　建议议程（40 分钟，确保当场表决）")
add_table(
    ["时段", "环节", "主导"],
    [
        ["0–5 min", "陈述灰度范围、暂缓项与表决请求", "产品研发 / 运营"],
        ["5–20 min", "三条底线逐条核验（每条 5 分钟，出示证据并当场答复）", "法务 / 信息安全"],
        ["20–30 min", "前置条件、缺口与容量校验答复（第五节）", "业务总监 / 法务 / 信息安全"],
        ["30–35 min", "三方表决", "三方"],
        ["35–40 min", "底线核验签署与附加条件确认", "三方"],
    ],
    [Cm(2.4), Cm(10.4), Cm(4.2)],
    size=9.5,
    band=True,
)

h1("附录 D　本稿不涉及的事项")
para("按本次评审范围约定，语音话术措辞、开场白文案、音色与交互风格优化等表述层议题不列入本次评审，"
     "也不构成放行条件，相关讨论转产品周会单独推进。第三节出现的播报触发词"
     "（“本次为 AI 智能语音助手来电”“转人工”“退订/别再打”）仅为合规机制的触发要素，"
     "不属于话术审校范围。", space_after=2)

out = "AI语音外呼上线决策评审稿_v1.0.docx"
doc.save(out)
print("saved:", out)
print("paragraphs:", len(doc.paragraphs), "tables:", len(doc.tables))
