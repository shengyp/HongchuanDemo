"""Generate the Software Copyright Operation Manual (DOCX + PDF) strictly following the reference manual style."""
from __future__ import annotations

from pathlib import Path
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "docs" / "功能模块截图_2026-12"
OUT_DOCX = ROOT / "docs" / "长尾知识补偿驱动的个性化营养食谱系统V1.0_使用说明书.docx"
OUT_PDF = ROOT / "docs" / "长尾知识补偿驱动的个性化营养食谱系统V1.0_使用说明书.pdf"

SYSTEM_NAME = "长尾知识补偿驱动的个性化营养食谱系统"
FONT_BODY = "宋体"
FONT_HEAD = "黑体"
FONT_LATIN = "Calibri"
COLOR_INK = RGBColor(0x1A, 0x1A, 0x1A)
COLOR_MUTED = RGBColor(0x55, 0x55, 0x55)


def set_run_font(run, font_cn: str = FONT_BODY, size_pt: float = 12.0, bold: bool = False, color=COLOR_INK):
    run.font.name = FONT_LATIN
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), font_cn)
    rfonts.set(qn("w:ascii"), FONT_LATIN)
    rfonts.set(qn("w:hAnsi"), FONT_LATIN)


def set_paragraph_style(p, size_pt=12.0, line_spacing=1.6, space_before=3, space_after=6, first_line_chars=0.0):
    pf = p.paragraph_format
    pf.line_spacing = line_spacing
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    if first_line_chars > 0:
        pf.first_line_indent = Pt(size_pt * first_line_chars)


def add_body_p(doc, text: str, bold_prefix: str | None = None, indent: bool = True, space_after: float = 7.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_paragraph_style(
        p,
        size_pt=12.0,
        line_spacing=1.65,
        space_before=2,
        space_after=space_after,
        first_line_chars=2.0 if indent else 0.0,
    )
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        set_run_font(r0, FONT_HEAD, 12.0, bold=True, color=COLOR_INK)
    r1 = p.add_run(text)
    set_run_font(r1, FONT_BODY, 12.0, bold=False, color=COLOR_INK)
    return p


def add_h1(doc, text: str, page_break_before: bool = False):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 15.0, bold=True, color=COLOR_INK)
    return p


def add_h2(doc, text: str, page_break_before: bool = False):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 13.0, bold=True, color=COLOR_INK)
    return p


def add_page_number_field(paragraph):
    run = paragraph.add_run()
    set_run_font(run, FONT_LATIN, 10.5, False, COLOR_MUTED)
    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def add_toc_field(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run()
    set_run_font(run, FONT_BODY, 11.5, False, COLOR_INK)
    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> TOC \o "1-2" \h \z \u </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    placeholder = parse_xml(r'<w:t %s>目录将在 Word 更新域后自动填充页码</w:t>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(placeholder)
    run._r.append(fld_end)


def set_section_page_start(section, start_num: int = 1):
    sect_pr = section._sectPr
    pg_num = sect_pr.find(qn("w:pgNumType"))
    if pg_num is None:
        pg_num = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num)
    pg_num.set(qn("w:start"), str(start_num))


def configure_margins(section):
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.4)
    section.left_margin = Cm(2.6)
    section.right_margin = Cm(2.6)
    section.header_distance = Cm(1.4)
    section.footer_distance = Cm(1.4)


def add_header_border(paragraph):
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = parse_xml(
        r'<w:pBdr %s><w:bottom w:val="single" w:sz="4" w:space="4" w:color="BFBFBF"/></w:pBdr>' % nsdecls("w")
    )
    ppr.append(pbdr)


class FigureCounter:
    def __init__(self):
        self.n = 0

    def next(self) -> int:
        self.n += 1
        return self.n


def add_figure(doc, counter: FigureCounter, img_name: str, caption: str, width_cm: float = 13.4):
    fig_num = counter.next()
    img_path = IMG_DIR / img_name
    if not img_path.exists():
        raise FileNotFoundError(f"Missing image: {img_path}")

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(3)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(2)
    p_cap.paragraph_format.space_after = Pt(9)
    p_cap.paragraph_format.line_spacing = 1.2
    r_cap = p_cap.add_run(f"图 {fig_num}  {caption}")
    set_run_font(r_cap, FONT_BODY, 10.5, bold=False, color=COLOR_INK)
    return fig_num


def add_step(doc, counter: FigureCounter, text_template: str, img_name: str, caption: str, width_cm: float = 13.4):
    next_num = counter.n + 1
    body_text = text_template.format(fig=next_num)
    p = add_body_p(doc, body_text, indent=True, space_after=4.0)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.keep_with_next = True
    add_figure(doc, counter, img_name, caption, width_cm=width_cm)


def build_manual():
    doc = docx.Document()
    counter = FigureCounter()

    # Configure base styles
    normal = doc.styles["Normal"]
    normal.font.name = FONT_LATIN
    normal.font.size = Pt(12)
    normal._element.get_or_add_rPr().append(
        parse_xml(r'<w:rFonts %s w:eastAsia="%s" w:ascii="%s" w:hAnsi="%s"/>' % (nsdecls("w"), FONT_BODY, FONT_LATIN, FONT_LATIN))
    )

    # ==================== 第 1 节：封面与目录（无页眉，目录页无正文页码干扰） ====================
    sec_front = doc.sections[0]
    configure_margins(sec_front)
    sec_front.different_first_page_header_footer = True

    # 封面（仿照参考软著极简两行风格）
    for _ in range(8):
        doc.add_paragraph()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(28)
    r_title = p_title.add_run(SYSTEM_NAME)
    set_run_font(r_title, FONT_HEAD, 22.0, bold=True, color=COLOR_INK)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_sub.paragraph_format.right_indent = Cm(1.2)
    p_sub.paragraph_format.space_before = Pt(10)
    r_sub = p_sub.add_run("使用说明书")
    set_run_font(r_sub, FONT_HEAD, 20.0, bold=True, color=COLOR_INK)

    # 目录页
    doc.add_page_break()
    p_toc_title = doc.add_paragraph()
    p_toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_toc_title.paragraph_format.space_before = Pt(4)
    p_toc_title.paragraph_format.space_after = Pt(14)
    r_toc = p_toc_title.add_run("目  录")
    set_run_font(r_toc, FONT_HEAD, 16.0, bold=True, color=COLOR_INK)
    add_toc_field(doc)

    # ==================== 第 2 节：正文（从第 1 页起编页码，统一页眉+居中页脚） ====================
    sec_body = doc.add_section(docx.enum.section.WD_SECTION.NEW_PAGE)
    configure_margins(sec_body)
    sec_body.different_first_page_header_footer = False
    sec_body.header.is_linked_to_previous = False
    sec_body.footer.is_linked_to_previous = False
    set_section_page_start(sec_body, 1)

    # 页眉：左侧系统名称（干净单行，不重复印页码）
    hp = sec_body.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run(SYSTEM_NAME)
    set_run_font(hr, FONT_BODY, 9.5, False, COLOR_MUTED)
    add_header_border(hp)

    # 页脚：统一居中页码
    fp = sec_body.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(fp)

    # ==================== 一、系统概述 ====================
    add_h1(doc, "一、系统概述", page_break_before=False)
    add_body_p(
        doc,
        "随着个性化健康饮食与营养管理需求的持续增长，用户在日常膳食搭配中常面临多维营养约束难以兼顾、常见食材结构单一以及小众长尾食材缺乏搭配依据等问题。为此，本团队研发了长尾知识补偿驱动的个性化营养食谱系统。系统以“知识可管理、搭配可推理、营养可验算、食谱可定制”为核心设计目标，旨在为用户提供高质量、可追溯的个性化营养食谱推荐与分析服务。",
    )
    add_body_p(
        doc,
        "系统围绕营养食谱构建与交互应用，集成了大模型中心、数据管理与知识图谱、营养食材关联分析、营养食谱 DIY 和营养食谱问答五个核心功能模块。一方面，通过统一纳管云端与本地大模型、接入并校验营养知识四元组与营养成分数据，支撑长尾食材搭配预测、现成食谱匹配以及超约束条件下的克重调整与定制食谱生成，形成完整的数据到食谱业务闭环；另一方面，提供知识图谱可视化关联分析、自拟食谱搭配证据与营养达标评分、以及附带候选食谱依据的多轮营养问答，方便用户直观检索、核查、评估与定制个性化营养方案。",
    )

    # ==================== 二、系统主要功能 ====================
    add_h1(doc, "二、系统主要功能", page_break_before=True)
    add_h2(doc, "2.1 系统功能模块结构")
    add_body_p(
        doc,
        "系统以“知识可管理、搭配可推理、营养可验算、食谱可定制”为核心设计目标，集成大模型中心、数据管理与知识图谱、营养食材关联分析、营养食谱 DIY 和营养食谱问答五个核心功能模块。每个功能模块下设若干操作子功能，整体功能模块划分如图 1 所示。",
    )
    add_figure(doc, counter, "fig0_module_tree.png", "系统功能模块划分", width_cm=15.6)

    add_h2(doc, "2.2 系统主要功能")
    add_body_p(doc, "本系统支持的主要任务及各功能点位置如下：", indent=True, space_after=5.0)
    add_body_p(
        doc,
        "位于顶部导航栏第 1 项。统一纳管云端 API 大模型与本地部署大模型，提供模型总数与可用状态统计、按名称或提供商筛选、新增模型接入配置、在线编辑模型参数与启用状态以及删除确认等管理功能，并实时同步至营养食谱问答与定制食谱生成模块。",
        bold_prefix="（1）大模型中心。",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 2 项，下设“用户营养知识管理”“营养数据管理”“知识图谱可视化”三个子页面。支持 CSV/JSON 格式四元组数据上传与逐行格式校验、数据集切换重命名与删除、四元组记录的新增编辑删除、多条件组合查询与置信度/实体统计；支持营养表与食谱组成导入及标准营养目录检索；支持力导向与环形两种布局的图谱探索、1～2 跳邻域展开及原文证据核查。",
        bold_prefix="（2）数据管理与知识图谱。",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 3 项，下设“食谱链接预测”“食谱预测”两个子页面。在食谱链接预测中，支持围绕目标食材与关系创建搭配预测任务，基于相似食材与关系可信度输出候选搭配列表及溯源依据；在食谱预测中，支持输入自然语言饮食需求自动识别热量、蛋白质、脂肪、碳水、膳食纤维、钠目标及偏好/忌口食材，优先从现成食谱匹配并展示食材营养关系图，未找到完全匹配食谱时自动展示差距分析，并支持自动或手动微调食材克重、逐项验算营养后结合所选大模型生成定制食谱方案。",
        bold_prefix="（3）营养食材关联分析。",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 4 项，下设“DIY 食谱评分”“食谱效果对比”两个子页面。支持用户自由录入自拟食谱名称、食材列表、克重、份数与六项营养目标，检索真实食谱库计算搭配证据支持分与营养目标得分，逐项核查每份营养达标情况与两两食材搭配依据；并支持在食谱效果对比页面查看引入长尾知识补偿前后的综合指标对比。",
        bold_prefix="（4）营养食谱 DIY。",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 5 项。采用左侧对话记录、中间问答交互、右侧回答依据的三栏工作台布局，默认选用 deepseek-v3.2 模型并支持实时切换大模型中心内的任意可用模型；支持快捷提问与多轮连续营养咨询，自动在右侧呈现本轮检索到的候选食谱及匹配分数，并支持新建会话、关键词检索与删除历史记录。",
        bold_prefix="（5）营养食谱问答。",
    )

    # ==================== 三、系统功能界面与操作 ====================
    add_h1(doc, "三、系统功能界面与操作", page_break_before=True)

    # ---------- 3.1 系统登录 ----------
    add_h2(doc, "3.1 系统登录", page_break_before=False)
    add_step(
        doc,
        counter,
        "打开系统后进入账号登录与注册页面。用户可在右侧表单切换“登录”或“注册”选项卡，输入账号与密码后点击“登录工作台”按钮进入主界面，并在顶部导航栏中切换各核心功能模块，如图 {fig} 所示。",
        "m1_01_login.png",
        "系统登录与注册入口",
    )

    # ---------- 3.2 大模型中心 (6 张图) ----------
    add_h2(doc, "3.2 大模型中心", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏中的“大模型中心”进入模型管理主页。页面上方展示模型总数、API 模型数、本地部署模型数及当前可用数四项统计卡片，下方分组列出 7 个云端 API 模型与 13 个本地部署模型，如图 {fig} 所示。",
        "m1_02_model_center_home.png",
        "查看大模型中心主页与模型分组",
    )
    add_step(
        doc,
        counter,
        "点击页面右上角“+ 添加模型”按钮，系统弹出“添加模型”配置对话框。用户需填写模型名称，在“模型类型”下拉框中选择“API 模型”或“本地部署模型”，补充模型描述并设定可用状态，如图 {fig} 所示。",
        "m1_03_add_model_type.png",
        "添加大模型并选择接入方式",
    )
    add_step(
        doc,
        counter,
        "在 API 模型分组中点击任意模型卡片（例如 deepseek-v3.2）右上角的编辑图标，可打开“编辑模型”对话框。用户可配置模型描述、API Key、Base URL、API 提供商及启用状态，点击“保存模型”即可更新配置，如图 {fig} 所示。",
        "m1_04_edit_api_model.png",
        "编辑云端 API 模型接入参数",
    )
    add_step(
        doc,
        counter,
        "在本地部署模型分组中点击任意本地模型卡片（例如 Qwen3-8B）的编辑图标，可维护本地推理服务地址、模型标识、备注信息及状态，便于私有化推理节点统一调度，如图 {fig} 所示。",
        "m1_05_edit_local_model.png",
        "编辑本地部署模型参数",
    )
    add_step(
        doc,
        counter,
        "在顶部搜索框中输入模型名称或提供商关键词（例如“GLM”），系统按关键词实时过滤云端 API 与本地部署两个分组中的匹配模型，并同步更新各分组数量徽章，如图 {fig} 所示。",
        "m1_06_model_search.png",
        "按关键词实时筛选大模型列表",
    )
    add_step(
        doc,
        counter,
        "点击任意模型卡片右上角删除图标，系统弹出“删除模型配置？”确认对话框并提示删除影响。点击“确认删除”即可移除所选模型，点击“取消”则返回模型列表，如图 {fig} 所示。",
        "m1_07_model_delete_confirm.png",
        "弹出确认对话框并删除大模型配置",
    )

    # ---------- 3.3 数据管理与知识图谱 (8 张图) ----------
    add_h2(doc, "3.3 数据管理与知识图谱", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏“数据管理与知识图谱”默认进入“用户营养知识管理”子页面。页面提供“功能模块主页”“数据管理”“查询与统计分析”三个切换入口，并展示已接入的营养知识图谱数据集列表，支持点击切换数据集、在线重命名或删除数据集，如图 {fig} 所示。",
        "m2_01_kg_home.png",
        "查看用户营养知识管理主页与数据集列表",
    )
    add_step(
        doc,
        counter,
        "点击“02 数据管理”选项卡进入上传格式检查与四元组管理界面。在上传区域选择 CSV 或 JSON 数据文件后，系统自动执行文件扩展名、体积与编码、必需四元组字段及逐行置信度范围校验，并展示前 8 条合法数据预览，确认无误后点击“通过检查并构建图谱”入库，如图 {fig} 所示。",
        "m2_02_kg_upload_check.png",
        "上传营养知识数据并执行格式校验",
    )
    add_step(
        doc,
        counter,
        "在四元组数据管理区中，用户可对当前数据集的四元组记录进行维护。点击“+ 新增四元组”按钮弹出记录编辑对话框，填写起始实体、实体类型、关系、目标实体、置信度、数据来源及原文证据后点击保存即可写入当前数据集，如图 {fig} 所示。",
        "m2_03_kg_quadruple_crud.png",
        "新增营养知识四元组记录",
    )
    add_step(
        doc,
        counter,
        "点击“03 查询与统计分析”选项卡，用户可按关键词、关系类型、实体类型与最小置信度进行多条件组合检索，并同步查看置信度分布柱状图、关系类型占比以及高频实体度统计，如图 {fig} 所示。",
        "m2_04_kg_query_stats.png",
        "多条件检索四元组并查看统计图表",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“营养数据管理”子页面，用户可查看当前营养计算数据集与食谱组成数据的接入状态，并支持下载模板文件及导入自定义食材营养表与食谱组成表，如图 {fig} 所示。",
        "m2_05_nutrition_data.png",
        "查看营养数据管理与数据导入界面",
    )
    add_step(
        doc,
        counter,
        "向下滚动至标准营养源目录区域，在搜索框中输入食材名称（如“Broccoli”）可按名称与编号实时检索食材的每百克能量、蛋白质、脂肪、碳水化合物、膳食纤维与钠含量，为食谱营养核算提供基础数据支撑，如图 {fig} 所示。",
        "m2_06_usda_catalog.png",
        "检索标准食材营养成分目录",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“知识图谱可视化”子页面，系统默认以力导向布局展示当前选中数据集的局部关联分析图。点击任意节点可切换中心实体，点击任意连线可在右侧详情面板查看关系类型、实体类型、置信度、数据来源及原文证据，如图 {fig} 所示。",
        "m2_07_kg_viz_graph.png",
        "以力导向布局查看营养知识图谱与连线证据",
    )
    add_step(
        doc,
        counter,
        "点击页面右上角“环形”布局按钮，并将工具栏中的“关联跳数”调整为“2 跳间接关联”后点击“关联分析 →”，系统自动切换为环形结构并展开二跳间接关联网络，同时在右侧面板统计局部节点度与关系分布，如图 {fig} 所示。",
        "m2_08_kg_viz_ring_depth2.png",
        "切换环形布局并展开二跳关联分析",
    )

    # ---------- 3.4 营养食材关联分析 (8 张图) ----------
    add_h2(doc, "3.4 营养食材关联分析", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏“营养食材关联分析”默认进入“食谱链接预测”子页面。页面上方可切换目标知识库并查看可用数据集、已创建任务及待核查建议数量，左侧列出历史预测记录，右侧展示当前选中任务的预测概览，如图 {fig} 所示。",
        "m3_01_link_pred_home.png",
        "查看食材搭配预测主页与任务列表",
    )
    add_step(
        doc,
        counter,
        "点击右上角“+ 新建搭配预测”按钮，系统弹出新建任务对话框。用户输入任务名称，从实体列表中选择目标食材（如“羽衣甘蓝”），选定关系类型与预测模型配置后，点击“创建并开始预测”即可提交分析任务，如图 {fig} 所示。",
        "m3_02_link_pred_create.png",
        "新建食材搭配预测任务",
    )
    add_step(
        doc,
        counter,
        "任务完成后，页面下方展示“推荐搭配列表”及右侧详细依据。系统按相似食材支持数与关系可信度对候选搭配排序（如“羽衣甘蓝 → 豆腐”“羽衣甘蓝 → 胡萝卜”），点击候选条目可查看参考食材、共同特点及原始食谱依据，如图 {fig} 所示。",
        "m3_03_link_pred_result.png",
        "查看推荐搭配排序结果与相似食材依据",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“食谱预测”子页面，用户可在输入框中直接描述能量、营养目标及偏好/忌口食材，也可点击“手动微调条件”展开营养数值与食材选择器进行精细设定，如图 {fig} 所示。",
        "m3_04_recipe_pred_query.png",
        "输入个性化饮食需求并微调约束条件",
    )
    add_step(
        doc,
        counter,
        "点击“查找食谱”按钮（或点击预设示例）后，若现有食谱库中存在符合要求的方案，系统自动进入“02 匹配食谱与依据”视图。左侧展示推荐摘要、候选食谱详情表、六项营养对照与知识图谱依据，右侧同步渲染食谱—食材—营养关系图，如图 {fig} 所示。",
        "m3_05_recipe_pred_kg_hit.png",
        "查看现成食谱匹配结果与营养关系图",
    )
    add_step(
        doc,
        counter,
        "用户可在左侧切换不同候选食谱标签页，也可直接点击右侧关系图中的任意食材或营养属性节点。点击后，图下方“节点属性详情”面板会实时显示该节点的类别、克重、营养成分及关联说明，如图 {fig} 所示。",
        "m3_06_recipe_pred_subgraph_switch.png",
        "切换候选食谱并核查关系图节点详情",
    )
    add_step(
        doc,
        counter,
        "当用户提出的饮食需求过于严格或包含食谱库尚未收录的新食材（如同时要求低热量、高蛋白、低钠并搭配黑松露）时，系统自动进入“03 未找到现成食谱”视图，清晰列出具体差距原因及最接近的参考基础食谱，并引导进入定制步骤，如图 {fig} 所示。",
        "m3_07_recipe_pred_kg_miss.png",
        "查看未找到现成食谱的差距分析与定制引导",
    )
    add_step(
        doc,
        counter,
        "点击“调整食材克重并生成新食谱 →”按钮进入“04 调整克重并生成”视图。左侧可选择基础食谱与来自大模型中心的生成模型、拖动滑块微调食材克重并逐项验算六项营养；右侧展示结合营养验算结果生成的定制食谱方案及参考依据，如图 {fig} 所示。",
        "m3_08_recipe_pred_refine_rag.png",
        "调整食材克重并结合大模型生成定制食谱",
    )

    # ---------- 3.5 营养食谱 DIY (6 张图) ----------
    add_h2(doc, "3.5 营养食谱 DIY", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏“营养食谱 DIY”进入“DIY 食谱评分”子页面。用户可在页面上方确认营养计算数据集与食谱证据数据集，在左侧“待评估 DIY 食谱”卡片中输入食谱名称、点击“+ 添加食材”配置食材种类与克重，并设置食谱份数，如图 {fig} 所示。",
        "m4_01_diy_input.png",
        "录入自拟食谱食材与份数信息",
    )
    add_step(
        doc,
        counter,
        "在右侧“每份营养目标”卡片中，用户可按个人需求设置能量、蛋白质、脂肪、碳水化合物、膳食纤维下限与钠含量上限六项营养目标，核对完成后点击“查找相关食谱并评分 →”提交评估，如图 {fig} 所示。",
        "m4_02_diy_targets.png",
        "配置每份营养目标并提交食谱评分",
    )
    add_step(
        doc,
        counter,
        "提交评估后，页面下方生成综合评估报告。系统分别计算并展示“搭配证据支持分”和“营养目标得分”，配合进度条与简要结论说明当前自拟食谱在搭配合理性与营养均衡度两方面的表现，如图 {fig} 所示。",
        "m4_03_diy_score_result.png",
        "查看 DIY 食谱综合评分结果",
    )
    add_step(
        doc,
        counter,
        "继续向下浏览“六项营养逐项核算”区域，系统逐一对照能量、蛋白质、脂肪、碳水、膳食纤维与钠的实际计算值与目标值，并标注每项指标是否达标及具体偏差方向，方便用户据此调整食材用量，如图 {fig} 所示。",
        "m4_04_diy_nutrient_check.png",
        "逐项核查 DIY 食谱六项营养达标情况",
    )
    add_step(
        doc,
        counter,
        "在评估结果底部的“食材搭配依据”区域，左侧列出检索到的高相关真实参考食谱，右侧逐对列示自拟食谱中两两食材的共现支持状态与参考说明，使评分结果有据可查，如图 {fig} 所示。",
        "m4_05_diy_evidence_detail.png",
        "核查自拟食谱的参考食谱与食材搭配依据",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“食谱效果对比”子页面，用户可配置对比条件并查看基础推荐与引入长尾知识补偿后的营养匹配度、长尾食材覆盖度及多组候选方案对比结果，如图 {fig} 所示。",
        "m4_06_evaluation_compare.png",
        "查看食谱推荐效果对比分析",
    )

    # ---------- 3.6 营养食谱问答 (6 张图) ----------
    add_h2(doc, "3.6 营养食谱问答", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏“营养食谱问答”进入三栏式对话工作台。左侧为历史对话记录栏，中间为主问答交互区并提供四条快捷提问入口，右上角默认选中 deepseek-v3.2 模型，右侧预留“回答依据”面板，如图 {fig} 所示。",
        "m5_01_qa_welcome.png",
        "进入营养食谱问答工作台主页",
    )
    add_step(
        doc,
        counter,
        "点击主标题右侧的“选择模型”下拉框，系统实时加载大模型中心内所有处于可用状态的云端 API 模型与本地部署模型，用户可按需一键切换当前对话所用模型，也可点击“配置模型 ↗”快速跳转至大模型中心，如图 {fig} 所示。",
        "m5_02_qa_model_dropdown.png",
        "展开并切换同步自大模型中心的问答模型",
    )
    add_step(
        doc,
        counter,
        "点击快捷问题卡片（例如“推荐含豆腐的食谱，并说明食材搭配和营养信息。”）或在底部输入框键入问题后点击“发送 ↑”，系统结合营养食谱知识库生成结构化回答，详细列出候选食谱配比与六项营养数值，如图 {fig} 所示。",
        "m5_03_qa_first_turn.png",
        "发送营养咨询并获取结构化食谱回答",
    )
    add_step(
        doc,
        counter,
        "在同一对话内继续追问长尾食材与知识补偿相关问题，对话区持续保留多轮上下文，右侧“回答依据”面板同步更新本轮检索到的候选食谱编号、名称、每份热量与蛋白质及匹配分数，便于用户核对回答来源，如图 {fig} 所示。",
        "m5_04_qa_references.png",
        "开展多轮追问并核查右侧回答依据",
    )
    add_step(
        doc,
        counter,
        "点击左侧边栏顶部的“+ 新建对话”按钮可开启全新独立会话，输入新的营养约束问题（例如“推荐一道能量约 550 kcal、高蛋白、低钠且含豆腐的营养食谱”）发送后，新会话自动保存至左侧列表顶部，如图 {fig} 所示。",
        "m5_05_qa_second_conversation.png",
        "新建独立会话并提出多约束食谱问题",
    )
    add_step(
        doc,
        counter,
        "当积累多条历史会话后，在左侧“搜索对话”输入框中输入关键词（如“豆腐”）即可快速过滤匹配的历史记录；点击任意记录可恢复完整上下文，点击条目右侧关闭图标可删除不需要的对话，如图 {fig} 所示。",
        "m5_06_qa_history_search.png",
        "按关键词检索与管理历史对话记录",
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved DOCX: {OUT_DOCX} (total figures: {counter.n})", flush=True)

    # Check forbidden terms in generated text
    all_text = "\n".join(p.text for p in doc.paragraphs)
    for bad in ("模拟", "演示", "CRUD", "环境配置", "系统内置", "#"):
        cnt = all_text.count(bad)
        print(f"  [CHECK] '{bad}': {cnt} occurrences", flush=True)


def export_pdf_and_update_toc():
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        wdoc = word.Documents.Open(str(OUT_DOCX.resolve()))
        time.sleep(0.8)
        # Update all fields & TOC so page numbers are exact
        for toc in wdoc.TablesOfContents:
            toc.Update()
        wdoc.Fields.Update()
        wdoc.Repaginate()
        time.sleep(0.5)
        total_pages = wdoc.ComputeStatistics(2)  # wdStatisticPages = 2
        wdoc.Save()
        wdoc.ExportAsFixedFormat(
            OutputFileName=str(OUT_PDF.resolve()),
            ExportFormat=17,  # wdExportFormatPDF
            OpenAfterExport=False,
            OptimizeFor=0,
            CreateBookmarks=1,
        )
        # Also inspect heading page numbers
        print(f"[OK] Exported PDF: {OUT_PDF}", flush=True)
        print(f"[STATS] Total pages (with cover + TOC): {total_pages}", flush=True)
        for p in wdoc.Paragraphs:
            style_name = str(p.Style.NameLocal)
            if "Heading 1" in style_name or "标题 1" in style_name or "Heading 2" in style_name or "标题 2" in style_name:
                pg = p.Range.Information(3)  # wdActiveEndPageNumber (body page num)
                adj = p.Range.Information(1)  # wdActiveEndAdjustedPageNumber
                print(f"  [{style_name}] {p.Range.Text.strip()} -> body_page={adj}, abs_page={pg}", flush=True)
        wdoc.Close(SaveChanges=False)
    finally:
        word.Quit()


if __name__ == "__main__":
    build_manual()
    export_pdf_and_update_toc()
