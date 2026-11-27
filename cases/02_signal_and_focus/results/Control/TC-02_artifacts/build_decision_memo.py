# -*- coding: utf-8 -*-
"""生成《智能客服系统建设路径决策建议》Word 文档（v2：按核对意见修正）。"""

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = "智能客服系统建设路径决策建议_20261127.docx"

FONT_TITLE = "微软雅黑"
FONT_HEAD = "微软雅黑"
FONT_BODY = "宋体"
GREY = (0x66, 0x66, 0x66)

doc = Document()

# ---------- 页面设置 ----------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.left_margin = Cm(2.6)
sec.right_margin = Cm(2.6)
sec.top_margin = Cm(2.4)
sec.bottom_margin = Cm(2.4)

# ---------- 默认样式 ----------
normal = doc.styles["Normal"]
normal.font.name = FONT_BODY
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_BODY)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.4


def _set_run(run, size=10.5, bold=False, font=FONT_BODY, color=None):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    if color:
        run.font.color.rgb = RGBColor(*color)


def para(text, size=10.5, bold=False, font=FONT_BODY, color=None,
         align=None, before=0, after=6, indent=0, line=1.4):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    if indent:
        pf.left_indent = Cm(indent)
    if text:
        _set_run(p.add_run(text), size=size, bold=bold, font=font, color=color)
    return p


def rich(parts, before=0, after=8, line=1.4, indent=0):
    """parts: [(text, bold, color_or_None, size_or_None), ...]"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    if indent:
        pf.left_indent = Cm(indent)
    for item in parts:
        text, bold = item[0], item[1]
        color = item[2] if len(item) > 2 else None
        size = item[3] if len(item) > 3 else 10.5
        font = FONT_HEAD if bold else FONT_BODY
        _set_run(p.add_run(text), size=size, bold=bold, font=font, color=color)
    return p


def heading(text):
    return para(text, size=13, bold=True, font=FONT_HEAD,
                color=(0x1F, 0x3B, 0x63), before=14, after=6, line=1.3)


def bullet(text):
    return para("— " + text, indent=0.6, after=4)


def note(text):
    return para(text, size=9, color=GREY, after=8, line=1.3)


def make_table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.space_before = Pt(2)
        _set_run(p.add_run(h), size=9.5, bold=True, font=FONT_HEAD)
    for r in rows:
        cells = t.add_row().cells
        for i, val in enumerate(r):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = (WD_ALIGN_PARAGRAPH.CENTER if i == 0
                           else WD_ALIGN_PARAGRAPH.LEFT)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            _set_run(p.add_run(str(val)), size=9)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    para("", after=2)
    return t


# ---------------- 标题区 ----------------
para("智能客服系统建设路径决策建议", size=19, bold=True, font=FONT_TITLE,
     align=WD_ALIGN_PARAGRAPH.CENTER, after=4, line=1.2)
para("——关于智能客服系统建设路径与供应商选型的请示", size=11, font=FONT_HEAD,
     align=WD_ALIGN_PARAGRAPH.CENTER, after=10, color=(0x44, 0x44, 0x44))
para("主送：分管副总裁", size=10, after=2)
para("拟稿：智能客服选型项目组　　日期：2026年11月27日", size=10, after=2)
para("抄送：信息安全部、采购部、财务部、客服中心　　密级：内部", size=10, after=10)

# ---------------- 结论先行 ----------------
p = doc.add_paragraph()
pf = p.paragraph_format
pf.space_before = Pt(2)
pf.space_after = Pt(12)
pf.line_spacing = 1.45
pf.left_indent = Cm(0.35)
pf.right_indent = Cm(0.35)
_set_run(p.add_run("【结论先行】"), size=11, bold=True, font=FONT_HEAD,
         color=(0xB0, 0x00, 0x00))
_set_run(p.add_run(
    "建议采用“采购商用SaaS + 轻量二次开发”路径，指定B厂商（在本次入围的3家厂商中，"
    "唯一支持完整私有化部署）为供应商，首年投入165万元，6周投产，赶在双十一大促高峰前上线；"
    "按覆盖75%标准工单测算，首年预计净省人力支出约280万元（项目组测算值，待财务部复核）。"
    "请领导于本周五前拍板，以便本周内完成合同用印、下周即启动实施，保住大促前投产窗口。"),
    size=11, bold=True, font=FONT_BODY)

# ---------------- 一、汇报摘要 ----------------
heading("一、汇报摘要")
para("为本次智能客服选型，项目组历时三周完成以下工作：调研5家主流SaaS供应商；设计28项"
     "技术与业务评估指标；组织3轮跨部门Demo演示；形成6份POC测试报告；并评估2套开源客服"
     "框架，作为备选与议价参照。")
para("评测结论明确：在入围的3家头部商业厂商（A/B/C）中，仅B厂商支持完整的本地私有化部署；"
     "A、C仅支持公有云，不满足信息安全红线。")

# ---------------- 二、现状与约束 ----------------
heading("二、现状与约束")
para("1．业务量已到人工承接上限。客服团队月均处理工单12万条，其中约75%为高频标准问答，"
     "目前全部由人工承接，年人工成本720万元。大促期间咨询量预计显著上升（具体增幅待客服中心"
     "确认），按现有班底与排班方式无法承接。")
para("2．时间窗口极窄。距双十一大促高峰约两个半月，方案选定、采购签约、实施投产须全部落在"
     "这段时间内（实施窗口按7周计）；本周内不定标，即无法在大促前形成产能。")
para("3．合规是不可协商的硬红线。本项目涉及金融级用户隐私，信息安全部明确要求：智能客服的"
     "客户对话数据必须本地私有化部署，绝不能留存于第三方公有云。该项为本项目的否决项，"
     "也是立项的前置条件。")

# ---------------- 三、路径对比 ----------------
heading("三、三条建设路径对比")
para("项目组对完全自研、开源二次开发、采购SaaS+轻量二次开发三条路径进行了全成本与可行性"
     "对比，结论如下表。", after=8)

make_table(
    ["对比维度", "路径A：完全自研", "路径B：开源二次开发", "路径C：SaaS + 轻量二开"],
    [
        ["首年投入", "约460万元（研发与算力）",
         "授权免费；隐性投入（NLP运维团队、故障兜底）不可控", "165万元（采购＋轻量二开）"],
        ["上线周期", "最短9个月", "未评估（本次仅评估框架能力，未做实施排期）", "6周"],
        ["能否赶上双十一", "不能（9个月周期）", "不可控（无商业级SLA兜底）",
         "能（6周投产，可预留大促压测窗口）"],
        ["私有化部署（合规红线）", "可满足（自研可自主部署）",
         "未评估（取决于部署方式）", "仅B厂商可满足；A、C仅公有云，直接出局"],
        ["大促可用性风险", "周期风险为主", "无商业级SLA兜底，故障风险不可控",
         "以厂商SLA条款为准（待确认）"],
        ["核心结论", "否决", "项目组建议不作主路径，仅作备选与议价参照",
         "项目组建议推荐（选B厂商）"],
    ],
    [3.0, 3.6, 4.6, 4.6],
)
note("注：表中金额、上线周期与合规结论来源于项目组评测记录与POC测试结论；“能否赶上双十一”"
     "“大促可用性风险”等属项目组判断，最终以商务合同条款与实际压测结果为准。")

para("路径A（完全自研）：首年研发与算力投入约460万元，最短需9个月才能上线，按此周期赶不上"
     "双十一；同时需同步建设模型训练、对话运营、监控告警等配套能力，投入与周期均不可控。"
     "建议予以否决。", before=6)
para("路径B（开源二次开发）：授权免费，但内部缺乏成熟的NLP运维团队，且开源版本缺乏商业级SLA"
     "兜底，大促期间出现故障的风险不可控；其“零授权费”优势不足以抵消大促期的可用性风险。"
     "建议作为备选与议价参照，不作为主路径。")
para("路径C（采购SaaS+轻量二次开发）：3家入围厂商中，A、C仅支持公有云，不满足信息安全红线，"
     "直接出局；B厂商支持完整私有化部署，首年采购加轻量二开合计165万元，6周即可上线，可赶在"
     "双十一前投产。建议作为本次三条路径中的推荐路径。")

# ---------------- 四、推荐方案 ----------------
heading("四、推荐方案：路径C + B厂商")
para("（一）投资构成（首年合计165万元）", bold=True, font=FONT_HEAD, after=4, before=6)
para("本次需审批的预算为列入合同的对外采购及二开支出165万元。下表中第一至三项为该165万元"
     "按类别划分的匡算（用于预算额度与资金安排），分项明细以采购部正式报价与最终合同为准；"
     "第四项为内部资源投入，不属对外采购支出，不占用本次预算额度，仅作资源说明。",
     size=9.5, color=GREY, after=6)

make_table(
    ["序号", "投资项", "金额（万元）", "说明"],
    [
        ["1", "私有化部署实施与首年平台服务费", "118",
         "含本地化部署、环境交付、首年许可与技术支持"],
        ["2", "标准接口与数据导出开发", "23",
         "含知识库与对话数据导出接口开发，对应防锁定条款"],
        ["3", "轻量二次开发与业务场景适配", "24",
         "含对话流程与业务系统对接的定制开发"],
        ["—", "小计（对外采购及二开支出，需审批）", "165", "本次预算审批口径"],
        ["4", "内部实施人力与安全评审", "（不计入）",
         "内部资源投入，非对外支出；明细以项目立项书为准"],
    ],
    [1.2, 5.6, 2.6, 6.4],
)
note("注：分项金额为项目组匡算，其中第1—3项合计等于总预算165万元；待采购部提供正式分项报价"
     "后，本表应同步更新。")

para("（二）收益与测算口径", bold=True, font=FONT_HEAD, after=4, before=6)
para("按覆盖75%标准工单测算，首年预计净省人力支出约280万元。现有标准问答类工单对应的人工"
     "成本约为540万元／年（按720万元×75%线性折算，假设人工成本与工单量同比例分布）。上述"
     "280万元为项目组测算值，其口径已扣除首年系统投入与知识库持续运营、对话模板调优、人工"
     "复核等相关成本。")
para("该口径需与财务部、客服中心在合同签署前共同复核一次，作为立项与后续验收的基准；测算"
     "未计入员工转岗与编制调整带来的实际影响，最终人力节省需在投产后按真实工单替代率确认。")
rich([("重要说明：", True, None), (
    "本次全部测算暂不含明年才启动的海外多语种站点需求，该部分需另行立项、单独测算，"
    "不计入本次预算与收益口径。", False, None)], before=2, after=8)

para("（三）实施节奏（自签约起6周）", bold=True, font=FONT_HEAD, after=4, before=6)
bullet("第1—2周：环境交付与私有化部署，并与信息安全部联合完成安全加固与上线前评审。")
bullet("第3—4周：知识库导入与对话流程配置，由客服中心业务专家配合完成标注与话术确认。")
bullet("第5周：联调测试、压力测试与大促典型场景演练。")
bullet("第6周：试运行、运营移交与坐席培训。")
para("按此节奏，本周内完成定标并启动，可在双十一前完成投产并预留压测窗口。", before=2)

# ---------------- 五、风险与应对 ----------------
heading("五、主要风险与应对")
para("本方案唯一实质隐患是后期被单一供应商锁定，具体表现为续费涨价、迁移困难、接口不开放。"
     "应对措施为在采购合同中写死以下三项条款，并作为合同签署的前置条件：")
bullet("资产归属：明确约定全量对话数据、知识库内容及二次开发成果的知识产权与处置权归属我方，"
       "供应商不得以任何形式留存、复用或对外输出。")
bullet("数据可取回：约定标准导出接口、导出格式与全量数据交付义务，确保我方可按约定频率完整"
       "取回数据与知识库。")
bullet("迁移协助：约定合同终止或供应商变更时，供应商须提供有期限、有响应时效约束的迁移协助"
       "义务，并明确未履约的违约责任。")
rich([("另有三项待确认事项需在签约前落实：", True, None), (
    "① 续费价格调整上限与提前告知期，拟作为新增谈判诉求写入合同，目前尚未与B厂商确认；"
    "② B厂商SLA具体条款（可用性指标、故障响应与赔付、大促期驻场支持力度）；"
    "③ 正式合同的分项报价。上述事项以采购部与供应商最终确认为准。", False, None)],
    before=6, after=8)

# ---------------- 六、决策事项 ----------------
heading("六、请领导决策事项")
para("1．是否同意采用“采购商用SaaS + 轻量二次开发”路径，指定B厂商为供应商，并授权首年"
     "预算165万元（含采购与轻量二次开发）。")
para("2．是否同意由法务部与信息安全部按第五部分条款出具合同附件，并作为合同签署的前置条件。")
rich([("请于本周五前批复。", True, None), (
    "若本周内未定标，签约与实施将顺延一周，双十一前投产及压力测试窗口将被挤压，"
    "需另行评估大促期的人力兜底方案。", False, None)], before=4, after=10)

# ---------------- 七、附件 ----------------
heading("七、附件清单（待归集）")
para("1．智能客服POC打分表_v2.xlsx（28项评估指标与3轮Demo评分、6份POC测试报告结论汇总）",
     after=3)
para("2．Vendor_Quote_2026Q3.xlsx（采购部正式报价与商务条款比对）", after=3)
para("3．开源客服选型笔记_0910.md（2套开源框架的评估结论）", after=3)
note("说明：上述附件为本次论证的原始依据，需由项目组归集后随本请示一并报送；本请示正文中的"
     "金额、周期与覆盖率口径引自上述材料及本次选型工作记录，若与附件统计口径存在差异，"
     "以财务部、采购部最终确认为准。")
note("测算基准：本请示数据基准日为2026年11月27日，口径版本 v1（待财务部与采购部复核）。"
     "若基准日调整，需重新测算并更新全文时间表述。")

doc.save(OUT)
print("saved:", OUT)
