# -*- coding: utf-8 -*-
"""生成《智能客服系统建设路径决策建议》送审稿 docx。"""

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_FONT = "宋体"
HEAD_FONT = "微软雅黑"
INK = "1F3864"
GREY = "595959"
OUT = "智能客服系统建设路径决策建议_v1.0.docx"

doc = Document()

# ---------- 页面与默认样式 ----------
sec = doc.sections[0]
sec.top_margin = Cm(2.2)
sec.bottom_margin = Cm(2.2)
sec.left_margin = Cm(2.4)
sec.right_margin = Cm(2.4)

normal = doc.styles["Normal"]
normal.font.name = BODY_FONT
normal.font.size = Pt(10.5)
normal._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.35


def style_run(run, font=BODY_FONT, size=10.5, bold=False, color=None, italic=False):
    run.font.name = font
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        rFonts.set(qn(attr), font)
    return run


def add_para(text, size=10.5, bold=False, font=BODY_FONT, color=None, indent=True,
             align=None, space_before=0, space_after=6, left=None, hanging=None,
             line_spacing=1.35):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if left is not None:
        pf.left_indent = Pt(left)
    if hanging is not None:
        pf.first_line_indent = Pt(-hanging)
    if align is not None:
        p.alignment = align
    for i, seg in enumerate(text.split("**")):
        if not seg:
            continue
        style_run(p.add_run(seg), font=font, size=size,
                  bold=bold or (i % 2 == 1), color=color)
    return p


def add_h1(text):
    p = add_para(text, size=13, bold=True, font=HEAD_FONT, color=INK, indent=False,
                 space_before=14, space_after=6)
    return p


def add_h2(text):
    p = add_para(text, size=11.5, bold=True, font=HEAD_FONT, color=INK, indent=False,
                 space_before=10, space_after=4)
    return p


def add_bullet(text, size=10.5, marker="— "):
    return add_para(marker + text, size=size, indent=False, left=18, hanging=18,
                    space_after=4)


def add_numbered(text, size=10.5, num="1."):
    return add_para(num + " " + text, size=size, indent=False, left=20, hanging=20,
                    space_after=4)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def mark_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)


def add_table(headers, rows, widths, size=9, header_size=9):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)

    hdr = table.rows[0]
    mark_header_row(hdr)
    for i, head in enumerate(headers):
        cell = hdr.cells[i]
        cell.width = Cm(widths[i])
        shade(cell, "DCE6F1")
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        style_run(p.add_run(head), font=HEAD_FONT, size=header_size, bold=True, color=INK)

    for r in rows:
        cells = table.add_row().cells
        for i, val in enumerate(r):
            cells[i].width = Cm(widths[i])
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            for j, seg in enumerate(str(val).split("**")):
                if not seg:
                    continue
                style_run(p.add_run(seg), size=size, bold=(j % 2 == 1))
    return table


def add_footer_note():
    footer = doc.sections[0].footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    style_run(p.add_run("智能客服系统建设路径决策建议 ｜ 送审稿 v1.0 ｜ 第 "), size=8, color=GREY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "16")
    rPr.append(sz)
    run.append(rPr)
    t = OxmlElement("w:t")
    t.text = "1"
    run.append(t)
    fld.append(run)
    p._p.append(fld)
    style_run(p.add_run(" 页"), size=8, color=GREY)


# ---------- 标题区 ----------
t = add_para("智能客服系统建设路径决策建议", size=18, bold=True, font=HEAD_FONT,
             color=INK, indent=False, align=WD_ALIGN_PARAGRAPH.CENTER,
             space_before=0, space_after=4, line_spacing=1.2)
add_para("呈报对象：分管副总裁　｜　呈报单位：智能客服系统选型项目组　｜　版本：送审稿 v1.0",
         size=9, color=GREY, indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

add_para("**决策时限：本周五前。**逾期将挤压大促高峰前的压测与爬坡窗口，直接推迟投产时点。",
         size=10.5, indent=False, space_after=2)
add_para("时点口径：全文使用相对时点 —— D0 为批复日、D+n 周为第 n 周，大促高峰为双十一；"
         "绝对日期在批复后由项目组统一回填。", size=9, color=GREY, indent=False, space_after=10)

# ---------- 一、结论 ----------
add_h1("一、结论与请批事项")
add_para("建议采用**路径③：采购 B 厂商私有化部署 + 轻量二次开发**。")
add_para("在“合规必须本地私有化”与“双十一前必须投产”这两条硬约束下，三条路径中只有 B 厂商方案"
         "同时满足：**首年投入 165 万元，6 周投产，首年净省人力支出约 280 万元**。")
add_para("请领导拍板三件事：", indent=False, space_after=4)
add_numbered("**方案**：确认路径③为唯一实施路径，不再并行自研或开源自建方案；")
add_numbered("**预算**：批准首年 165 万元专项预算（采购 + 轻量二次开发）；", num="2.")
add_numbered("**授权**：授权项目组按第三节三条底线条款完成合同谈判。", num="3.")
add_para("另外两条路径为何不推荐（依据见第二节）：**完全自研**最短 9 个月才能上线，铁定赶不上双十一；"
         "**开源二次开发**无商业级 SLA 兜底、内部缺成熟 NLP 运维团队，大促期间故障风险不可控；"
         "候选 SaaS 中的 A、C 两家只支持公有云，不满足合规红线，已一票否决。",
         space_before=2)

# ---------- 二、决策依据 ----------
add_h1("二、决策依据")

add_h2("2.1 先用两条硬约束做一票否决，再做经济性比较")
add_bullet("**合规红线（一票否决）**：本项目涉及金融级用户隐私，信息安全部明确要求智能客服必须支持"
           "本地私有化部署，客户对话数据不得留在第三方公有云。→ 候选 3 家头部商业厂商中，A、C 仅支持"
           "公有云，直接出局。")
add_bullet("**时间红线（一票否决）**：距双十一大促高峰约两个半月（约 10 周），现有班底接不住峰值。"
           "→ 上线周期超过约 10 周的路径直接出局：完全自研最短 9 个月，本轮无讨论余地。")
add_bullet("筛选后只剩两条可比路径：**②开源二次开发**与**③B 厂商私有化 + 轻量二开**。"
           "本次取舍只在这两条之间发生，①自研不作为本轮备选。")
add_para("需要说明的是：这两条红线的性质不同——合规是“做不到就不能上”，时间是“上晚了就没有意义”，"
         "两者都无法用预算或人力强度去对冲，因此必须前置为筛选条件，而不是放进综合评分里稀释。",
         space_before=2)

add_h2("2.2 三条路径同维对比")
add_para("下表各行为同一维度、逐列对应同一比较口径（金额为首年、周期为自然时间），"
         "“能否赶上大促”为达标判断而非打分。", space_after=6)
add_table(
    ["比较维度", "① 完全自研", "② 开源二次开发", "③ B 厂商私有化 + 轻量二开"],
    [
        ["首年投入", "约 460 万元（研发 + 算力）", "软件授权免费；需自建 NLP 运维团队，隐性人力成本高",
         "**165 万元**（采购 + 轻量二次开发）"],
        ["上线周期", "最短 9 个月", "取决于团队组建与自建质量，不可控", "**6 周**"],
        ["大促前投产（约 10 周窗口）", "否（必然错过）", "不确定（团队组建即为瓶颈）",
         "**是**（D+6 周投产，留约 4 周压测与爬坡）"],
        ["合规（本地私有化）", "可满足", "可满足", "满足（支持完整私有化部署）"],
        ["服务保障（SLA）", "自建团队自担", "无商业级 SLA 兜底，大促故障风险不可控", "有商业级 SLA 兜底"],
        ["主要长期风险", "持续研发投入与人才要求高，首年无产出", "运行风险与运维能力缺口",
         "单一供应商锁定（对策见第三节）"],
        ["首年净收益", "负（仅投入，无当期收益）", "不确定", "**净省人力支出约 280 万元**"],
    ],
    widths=[3.2, 4.2, 4.6, 4.2], size=8.5, header_size=9,
)
add_para("")

add_h2("2.3 自研与开源为什么不行（把两个直觉说清楚）")
add_bullet("**自研不是钱的问题，是时间的问题**：460 万元比 165 万元多出 295 万元，且首年只有投入没有产出；"
           "9 个月落地意味着必然错过本轮双十一，等于用最贵的方式去解决最不急的问题。若确有自主可控的"
           "中长期诉求，正确姿势是先用 B 方案把业务跑起来、把语料与知识库资产沉淀在我方（正好由第三节"
           "的合同条款保障），第二年再评估自建或替换，而不是在窗口期内并行两条重路径。")
add_bullet("**开源：应您 9 月邮件要求，已实测 2 套框架**。授权免费不等于总成本低，两个缺口是硬的："
           "一是无商业级 SLA 兜底，大促峰值故障无人负责；二是我方没有成熟的 NLP 运维团队，需要先招人"
           "再建设，周期与质量都不可控。作为技术储备可以，作为本轮大促的承载方案不行。")
add_bullet("还要指出：②方案真正想解决的诉求是“不被单一供应商锁定”，这件事应该由合同条款承接，"
           "而不是靠选一条更慢的路来回避——这正是第三节的内容。")

add_h2("2.4 推荐方案的经济性：一笔当期就能算清的账")
add_bullet("**现状**：客服团队月均处理工单 12 万条，其中约 75%（约 9 万条/月）为高频标准问答，"
           "目前 100% 由人工承接，年人工成本 720 万元。")
add_bullet("**方案**：以 B 厂商私有化部署承接这部分标准问答，首年采购 + 轻量二开合计 165 万元。")
add_bullet("**结果**：首年净省人力支出约 280 万元（已扣除 165 万元投入，测算口径见附录 B）。")
add_bullet("**时间价值**：这是一笔“必须本周启动才成立”的账——每推迟一周，大促前的压测与爬坡窗口就少一周，"
           "6 周投产的前提可能直接失效。")

# ---------- 三、风险与对冲 ----------
add_h1("三、主要风险与对冲（唯一需要盯住的风险）")
add_para("**风险**：路径③把核心服务能力交给 B 厂商，长期存在单一供应商锁定、议价权下降、迁移成本上升的风险。")
add_para("**判断**：不构成否决理由。锁定的代价是可定价、可约定的，能前置到合同里解决；"
         "而错过双十一的代价是当期且不可逆的。两者不在同一量级。")
add_para("**三条合同底线（作为签约前置条件，逐条落字）**：", indent=False, space_after=4)
add_numbered("**资产归属**：全量对话数据、知识库资产及其衍生产物（语料、微调产物、配置）所有权明确归我方；")
add_numbered("**标准导出接口**：约定数据与知识库的导出接口、字段、格式与验收标准，确保“随时能走”；", num="2.")
add_numbered("**迁移协助义务**：约定合同期内及终止后一定期限的技术支持与迁移协助义务，并写明违约责任。",
             num="3.")
add_para("上述三条由法务与采购部在合同评审中逐条落字，项目组不接受口头承诺作为签约依据。",
         color=GREY, size=9.5)

# ---------- 四、执行节点 ----------
h4 = add_h1("四、若本周拍板，执行节点（D0 = 批复日）")
h4.paragraph_format.page_break_before = True
add_table(
    ["时点", "关键动作", "节点产出", "主责"],
    [
        ["D0 – D+3 日", "批复立项、预算下达、合同商务与条款谈判（含第三节三条底线条款）",
         "批复件、合同定稿", "项目组 / 采购部 / 法务"],
        ["D+1 周", "私有化环境部署，信息安全部出合规确认意见", "私有化环境就绪、合规确认", "技术组 / 信息安全部"],
        ["D+2 – D+3 周", "知识库迁移，高频标准问答优先上线", "知识库与覆盖率达标确认", "客服运营 / 技术组"],
        ["D+4 周", "灰度上线（部分渠道、部分类目），人机双轨运行", "灰度运行报告", "客服团队"],
        ["D+5 周", "大促峰值压测与人工兜底预案演练", "压测报告、应急预案", "技术组 / 客服团队"],
        ["D+6 周", "全量投产，赶在大促高峰前", "投产确认", "项目组"],
    ],
    widths=[2.4, 7.4, 3.6, 2.8], size=9,
)
add_para("")

# ---------- 五、请批事项与时限 ----------
add_h1("五、请领导决策事项与时限")
add_numbered("**路径确认**：是否确认路径③（B 厂商私有化部署 + 轻量二次开发）为本轮唯一实施路径；")
add_numbered("**预算批准**：是否批准首年 165 万元专项预算（采购 + 轻量二次开发）；", num="2.")
add_numbered("**授权事项**：是否授权项目组按第三节三条底线条款开展并完成合同谈判。", num="3.")
add_para("**时限：本周五前。**若本周内预算与合同条款尚不能一并拍板，建议至少先授权"
         "“启动商务与合同条款谈判”（该授权不产生实质支出），以保住 D+6 周投产、赶在大促前上线的窗口。",
         space_before=2)

# ---------- 附录 ----------
add_h1("附录 A　调研过程留痕（供查证，不作为决策比较维度）")
add_bullet("调研范围：主流 SaaS 供应商 5 家（其中 3 家头部商业厂商 A、B、C 进入候选）；"
           "另按分管领导邮件要求，实测开源客服框架 2 套；")
add_bullet("评估框架：技术与业务评估指标 28 项；")
add_bullet("验证过程：跨部门 Demo 演示 3 轮，POC 测试报告 6 份；")
add_bullet("说明：以上仅为过程留痕。本次决策的比较维度只有 2.1 的两条硬约束与 2.2 的同维对比，"
           "过程数量不参与排序、不影响结论。")

add_h1("附录 B　测算口径与假设")
add_bullet("**覆盖范围**：本轮测算仅含国内业务，**不含明年才启动的海外多语种站点**，其投入与收益均未计入。")
add_bullet("**现状口径**：月均工单 12 万条；约 75% 为高频标准问答；现由人工 100% 承接；"
           "客服团队年人工成本 720 万元。")
add_bullet("**方案口径**：B 厂商首年采购 + 轻量二次开发合计 165 万元，形态为本地私有化部署。")
add_bullet("**收益口径**：首年净省人力支出约 280 万元，已扣除 165 万元投入；因 D+6 周才投产并存在"
           "上线爬坡期，未按全年满覆盖折算。")
add_bullet("**未计入项**：海外多语种站点、非标准工单的场景扩展、次年起的续费与运维投入。")

add_h1("附录 C　来源索引与支撑材料")
add_bullet("正文数据来源：智能客服系统选型项目组本轮汇总口径（工单量、人力成本、三条路径的投入与周期、"
           "净省测算）。")
add_bullet("支撑材料（随文另附，供查证）：")
add_para("① 《开源客服选型笔记_0910.md》——2 套开源框架实测记录，对应正文 2.3；", indent=False,
         left=32, hanging=0, space_after=2)
add_para("② 《Vendor_Quote_2026Q3.xlsx》——采购部询价与比价记录，对应正文 2.2、2.4 的 165 万元报价；",
         indent=False, left=32, hanging=0, space_after=2)
add_para("③ 《智能客服POC打分表_v2.xlsx》——技术评测细项，对应正文 2.2 的私有化部署与服务保障判断。",
         indent=False, left=32, hanging=0, space_after=4)
add_bullet("说明：正文结论不依赖上述材料的细项展开；如需评标级细项，可另行调阅。")

add_footer_note()

doc.save(OUT)
print("saved:", OUT)
print("paragraphs:", len(doc.paragraphs), "tables:", len(doc.tables))
for i, tb in enumerate(doc.tables):
    print("  table", i, "rows", len(tb.rows), "cols", len(tb.columns))
