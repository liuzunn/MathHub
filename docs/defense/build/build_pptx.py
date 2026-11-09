from __future__ import annotations

import os
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

ROOT = r"D:\Codex\Projects\MathHub"
OUT = os.path.join(ROOT, "docs", "defense")
SHOTS = os.path.join(ROOT, "docs", "screenshots")
FONT = "Microsoft YaHei"

NAVY = RGBColor(15, 26, 58)
INK = RGBColor(31, 42, 68)
MUTED = RGBColor(107, 114, 128)
VIOLET = RGBColor(109, 100, 200)
BLUE = RGBColor(73, 118, 239)
MINT = RGBColor(47, 125, 79)
LINE = RGBColor(224, 228, 238)
FOG = RGBColor(246, 247, 251)
WHITE = RGBColor(255, 255, 255)
PALE_VIOLET = RGBColor(241, 239, 255)
PALE_BLUE = RGBColor(238, 243, 255)
PALE_MINT = RGBColor(232, 246, 236)


def solid(shape, color):
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    try:
        shape.shadow.inherit = False
    except Exception:
        pass


def line_rect(slide, x, y, w, h, fill=WHITE, outline=LINE, radius=0.08, width=1.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if outline is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = outline
        shp.line.width = Pt(width)
    shape_shadow(shp)
    return shp


def shape_shadow(shape):
    try:
        shape.shadow.inherit = False
        spPr = shape._element.spPr
        effect = spPr.find(qn("a:effectLst"))
        if effect is None:
            from lxml import etree
            effect = etree.SubElement(spPr, qn("a:effectLst"))
            from lxml import etree
            outer = etree.SubElement(effect, qn("a:outerShdw"))
            outer.set("blurRad", "114300")
            outer.set("dist", "19050")
            outer.set("dir", "5400000")
            outer.set("algn", "ctr")
            outer.set("rotWithShape", "0")
            clr = etree.SubElement(outer, qn("a:srgbClr"))
            clr.set("val", "111C3A")
            alpha = etree.SubElement(clr, qn("a:alpha"))
            alpha.set("val", "12000")
    except Exception:
        pass


def set_font(run, size=14, color=INK, bold=False, italic=False, font=FONT):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = font
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {"typeface": font})
            rPr.append(el)
        else:
            el.set("typeface", font)


def text(slide, x, y, w, h, content, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT,
         spacing=1.16, anchor=MSO_ANCHOR.TOP, italic=False, margin=0.0):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    lines = content.split("\n") if isinstance(content, str) else content
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(0)
        run = p.add_run()
        run.text = line
        set_font(run, size, color, bold, italic)
    return box


def kicker(slide, value):
    text(slide, 0.72, 0.40, 8.0, 0.25, value, 10, VIOLET, True)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.72), Inches(0.70), Inches(0.55), Inches(0.035))
    solid(bar, VIOLET)


def header(slide, kicker_text, title, page, source="MathHub · 2026 届毕业设计答辩"):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    kicker(slide, kicker_text)
    text(slide, 0.72, 0.82, 11.9, 0.72, title, 25, NAVY, True, spacing=1.1)
    rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.72), Inches(1.48), Inches(11.9), Inches(0.012))
    solid(rule, LINE)
    text(slide, 0.72, 7.13, 9.5, 0.22, source, 8, MUTED)
    text(slide, 12.0, 7.13, 0.6, 0.22, str(page), 8, MUTED, align=PP_ALIGN.RIGHT)


def shot(slide, name, x, y, w, h, caption=None, pad=0.06):
    path = name if os.path.isabs(name) else os.path.join(SHOTS, name)
    im = Image.open(path)
    iw, ih = im.size
    scale = min((w - pad * 2) / iw, (h - pad * 2) / ih)
    dw, dh = iw * scale, ih * scale
    line_rect(slide, x, y, w, h, WHITE, LINE, 0.05, 1.0)
    slide.shapes.add_picture(path, Inches(x + (w - dw) / 2), Inches(y + (h - dh) / 2), Inches(dw), Inches(dh))
    if caption:
        text(slide, x, y + h + 0.05, w, 0.22, caption, 8, MUTED)


def pill(slide, x, y, w, h, num, title, sub):
    line_rect(slide, x, y, w, h, WHITE, LINE, 0.14, 1.0)
    circle = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.16), Inches(y + 0.15), Inches(0.34), Inches(0.34))
    solid(circle, PALE_VIOLET)
    text(slide, x + 0.16, y + 0.17, 0.34, 0.3, num, 9, VIOLET, True, PP_ALIGN.CENTER)
    text(slide, x + 0.58, y + 0.12, w - 0.7, 0.3, title, 12, NAVY, True)
    text(slide, x + 0.58, y + 0.43, w - 0.7, 0.5, sub, 8.5, MUTED, spacing=1.05)


def arrow(slide, x, y, w):
    shp = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(0.18))
    solid(shp, VIOLET)


def table(slide, x, y, w, h, data, widths, header_row=True):
    shape = slide.shapes.add_table(len(data), len(data[0]), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shape.table
    for i, width in enumerate(widths):
        tbl.columns[i].width = Inches(width)
    for r, row in enumerate(data):
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.margin_left = Inches(0.12)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.05)
            cell.margin_bottom = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if (header_row and r == 0) else (WHITE if r % 2 else FOG)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = str(value)
            set_font(run, 11 if r == 0 else 10.5, WHITE if (header_row and r == 0) else INK, r == 0)
    return shape


def notes(slide, content):
    slide.notes_slide.notes_text_frame.text = content


def make_backgrounds():
    W, H = 2400, 1350
    img = Image.new("RGB", (W, H), (10, 18, 42))
    draw = ImageDraw.Draw(img)
    # vertical gradient
    for y in range(H):
        t = y / H
        r = int(10 + 12 * t)
        g = int(18 + 18 * t)
        b = int(42 + 34 * t)
        draw.line((0, y, W, y), fill=(r, g, b))
    # grid
    for x in range(0, W, 120):
        draw.line((x, 0, x, H), fill=(24, 38, 76), width=1)
    for y in range(0, H, 120):
        draw.line((0, y, W, y), fill=(24, 38, 76), width=1)
    # violet glow
    overlay = Image.new("RGB", (W, H), (0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((W - 820, -380, W + 380, 820), fill=(26, 22, 64))
    img = Image.blend(img, overlay, 0.28)
    # accent arcs
    draw = ImageDraw.Draw(img)
    draw.arc((W - 900, 160, W + 220, 1280), 200, 340, fill=(69, 58, 132), width=3)
    draw.arc((W - 780, 260, W + 120, 1180), 200, 340, fill=(49, 42, 104), width=2)
    img.save(os.path.join(OUT, "cover-bg.png"))
    # architecture slide crop: drop the diagram's own title band
    arch = Image.open(os.path.join(OUT, "mathhub-architecture.png"))
    arch.crop((0, 170, arch.width, min(arch.height, 1320))).save(os.path.join(OUT, "architecture-slide.png"))


def build():
    make_backgrounds()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. Cover
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(os.path.join(OUT, "cover-bg.png"), 0, 0, prs.slide_width, prs.slide_height)
    text(s, 0.95, 0.72, 5.0, 0.3, "MATHHUB / 2026", 10, RGBColor(166, 174, 204), True)
    text(s, 0.95, 2.05, 9.5, 0.9, "MathHub", 58, WHITE, True)
    text(s, 0.95, 2.95, 10.5, 0.65, "数学建模学习平台", 30, WHITE, True)
    text(s, 0.95, 3.68, 8.6, 0.35, "课程 · 资料 · AI 问答 · 知识图谱", 15, RGBColor(203, 207, 228))
    line = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(4.35), Inches(1.2), Inches(0.045))
    solid(line, VIOLET)
    text(s, 0.95, 4.58, 7.2, 0.3, "让每一次建模探索，都有迹可循。", 14, RGBColor(166, 174, 204))
    text(s, 0.95, 6.68, 7.5, 0.3, "毕业设计答辩 · 2026 年 11 月", 12, WHITE)
    text(s, 0.95, 6.98, 8.5, 0.25, "演示环境：localhost:5173  ·  仓库：github.com/liuzunn/MathHub", 8.5, RGBColor(146, 156, 190))
    notes(s, "开场：MathHub 面向数学建模课程，把课程、资料、AI 问答和知识图谱放进同一条学习路径。演示环境为本地开发栈，完整代码在 GitHub 仓库。")

    # 2. Problem
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "01 / 背景与目标", "资料不少，学习路径却没有被连起来", 2)
    text(s, 0.72, 1.82, 5.9, 0.62, "数学建模学习横跨课程、资料、竞赛与工具；现有工具各管一段，学习者很难从“看到资料”走到“用对资料”。", 13, INK, spacing=1.35)
    bullets = [
        ("资料散落在网盘、群聊与个人电脑", "课程资料没有统一入口，版本与权限靠人工维护。"),
        ("通用 AI 能回答，却说不清依据", "回答无法回到页码、段落或幻灯片，难以复核。"),
        ("课程权限靠人工，教师难以闭环", "成员、发布、检索与审计没有形成可验证的链路。"),
    ]
    y = 2.78
    for title, sub in bullets:
        dot = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.76), Inches(y + 0.08), Inches(0.09), Inches(0.09))
        solid(dot, VIOLET)
        text(s, 0.98, y, 5.6, 0.28, title, 12.5, NAVY, True)
        text(s, 0.98, y + 0.30, 5.6, 0.28, sub, 9, MUTED)
        y += 0.72
    line_rect(s, 7.25, 1.82, 5.2, 3.92, RGBColor(250, 251, 254), LINE, 0.04, 1.0)
    text(s, 7.55, 2.08, 4.6, 0.25, "一条可验证的路径", 10, VIOLET, True)
    text(s, 7.55, 2.48, 4.55, 0.62, "课程 → 资料 → 检索 → 问答 → 图谱", 19, NAVY, True)
    text(s, 7.55, 3.22, 4.55, 0.7, "目标不是再造一个聊天框，而是把授权、资料与引用接起来。", 11, INK, spacing=1.4)
    text(s, 7.55, 4.18, 4.55, 1.0, "演示库\n11 个账号 · 1 门课程 · 5 份资料\n10 个竞赛 · 22 条赛题/论文条目", 9.5, MUTED, spacing=1.55)
    text(s, 0.72, 6.58, 8.8, 0.25, "从“有资料”到“用对资料”，用可追溯的引用把答案锚回原文。", 9, MUTED)
    notes(s, "问题不是缺工具，而是缺一条被连接起来的学习路径。MathHub 的三条设计约束：课程内授权、资料可追溯、问答有引用。")

    # 3. Architecture (native, legible shapes; detailed editable diagram in drawio)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "02 / 系统架构", "一条请求穿过四层，权限在每一层收口", 3)

    line_rect(s, 0.72, 1.72, 2.25, 4.5, FOG, LINE, 0.05, 1.0)
    text(s, 0.92, 1.86, 1.9, 0.25, "用户侧", 9, VIOLET, True)
    line_rect(s, 0.9, 2.2, 1.9, 1.25, WHITE, LINE, 0.12, 1.0)
    text(s, 1.05, 2.36, 1.6, 0.3, "浏览器 SPA", 11.5, NAVY, True)
    text(s, 1.05, 2.7, 1.6, 0.6, "Vue 3 + TypeScript\n学生 / 教师 / 管理员", 8.5, MUTED, spacing=1.3)
    line_rect(s, 0.9, 3.65, 1.9, 0.9, WHITE, LINE, 0.12, 1.0)
    text(s, 1.05, 3.82, 1.6, 0.55, "响应式界面\n1440 / 768 / 390", 9, INK, spacing=1.3)
    line_rect(s, 0.9, 4.75, 1.9, 0.9, PALE_VIOLET, None, 0.12, 0)
    text(s, 1.05, 4.92, 1.6, 0.55, "会话 Cookie + CSRF\n角色 / 对象级权限", 8.5, VIOLET, spacing=1.3)

    line_rect(s, 3.18, 1.72, 1.95, 4.5, FOG, LINE, 0.05, 1.0)
    text(s, 3.38, 1.86, 1.6, 0.25, "接入层", 9, VIOLET, True)
    line_rect(s, 3.36, 2.2, 1.6, 1.75, WHITE, LINE, 0.1, 1.0)
    text(s, 3.52, 2.38, 1.3, 0.3, "Nginx", 11.5, NAVY, True)
    text(s, 3.52, 2.72, 1.3, 0.95, "生产 HTTP :8081\n开发 Vite :5173\n/actuator 仅管理员", 8.2, MUTED, spacing=1.3)
    line_rect(s, 3.36, 4.2, 1.6, 1.2, PALE_MINT, None, 0.1, 0)
    text(s, 3.52, 4.4, 1.3, 0.8, "静态资源\n反向代理\nHTTPS 可选", 8.2, MINT, spacing=1.3)
    text(s, 3.45, 5.68, 1.45, 0.3, "Vite 代理 :5173→8080", 7.5, MUTED)

    line_rect(s, 5.35, 1.72, 4.35, 4.5, RGBColor(250, 251, 254), LINE, 0.04, 1.0)
    text(s, 5.58, 1.86, 3.9, 0.3, "Spring Boot 3.4 · Java 21", 12, NAVY, True)
    text(s, 5.58, 2.16, 3.9, 0.25, "业务边界与会话鉴权", 8.2, MUTED)
    modules = [
        ("认证 / RBAC", "Session · CSRF\n角色 · 对象级"),
        ("课程与资源", "上传 · 发布 · 分页"),
        ("问答编排", "授权检索 · 引用"),
        ("知识图谱", "节点 · 关系 · 资料"),
        ("管理 / 审计", "账号 · 审计 · 授权"),
        ("搜索 / 发现", "全局搜索 · 最新资料"),
    ]
    for i, (name, sub) in enumerate(modules):
        col, row = i % 2, i // 2
        x = 5.55 + col * 2.0
        y = 2.48 + row * 1.05
        fill = PALE_VIOLET if i == 0 else WHITE
        line_rect(s, x, y, 1.9, 0.9, fill, LINE, 0.12, 0.8)
        text(s, x + 0.12, y + 0.1, 1.66, 0.25, name, 9.5, NAVY, True)
        text(s, x + 0.12, y + 0.38, 1.66, 0.45, sub, 7.3, MUTED, spacing=1.15)
    line_rect(s, 5.55, 5.68, 3.95, 0.38, NAVY, None, 0.08, 0)
    text(s, 5.62, 5.76, 3.8, 0.22, "方法级 @PreAuthorize · 审计日志", 7.5, WHITE, align=PP_ALIGN.CENTER)

    line_rect(s, 9.93, 1.72, 2.7, 4.5, FOG, LINE, 0.05, 1.0)
    text(s, 10.12, 1.86, 2.3, 0.25, "数据与 AI", 9, VIOLET, True)
    line_rect(s, 10.08, 2.2, 1.22, 0.95, WHITE, LINE, 0.1, 0.8)
    text(s, 10.14, 2.3, 1.1, 0.7, "MySQL 8.4\n业务 / 审计\n权限数据", 7.3, INK, spacing=1.15)
    line_rect(s, 11.4, 2.2, 1.1, 0.95, WHITE, LINE, 0.1, 0.8)
    text(s, 11.46, 2.3, 1.0, 0.7, "本地文件\nPDF/DOCX\nPPTX", 7.3, INK, spacing=1.15)
    line_rect(s, 10.08, 3.42, 2.42, 1.1, PALE_VIOLET, None, 0.08, 0)
    text(s, 10.2, 3.52, 2.2, 0.25, "FastAPI AI Service", 8.5, VIOLET, True)
    text(s, 10.2, 3.8, 2.2, 0.6, "解析 → 分块 → 嵌入\n→ 检索 → 生成", 7.3, INK, spacing=1.15)
    line_rect(s, 10.08, 4.78, 1.18, 0.95, WHITE, LINE, 0.1, 0.8)
    text(s, 10.14, 4.9, 1.05, 0.7, "Chroma\n向量库\n索引", 7.3, INK, spacing=1.15)
    line_rect(s, 11.4, 4.78, 1.1, 0.95, PALE_MINT, None, 0.1, 0)
    text(s, 11.46, 4.9, 1.0, 0.7, "Ollama\nembed + qwen\n本地生成", 7.2, MINT, spacing=1.15)
    text(s, 10.08, 5.88, 2.4, 0.22, "内部 Key · 可读资源 ID", 7.2, MUTED)

    arrow(s, 2.97, 3.18, 0.2)
    arrow(s, 5.13, 3.18, 0.2)
    arrow(s, 9.72, 3.18, 0.2)
    text(s, 0.72, 6.42, 11.9, 0.3, "权限在每一层收窄：入口 → 角色 → 课程成员 → 资源状态 → AI 可读范围。", 9, MUTED)
    notes(s, "这一页只画主链路，细节在可编辑的 drawio 中：浏览器 SPA 经 Nginx 进入 Spring Boot，业务层负责会话、RBAC 和对象级授权；数据层是 MySQL 与本地文件；AI 层由 FastAPI 接入 Chroma 和宿主 Ollama。Spring 调用 AI 服务时携带内部密钥，检索前只传当前用户可读的资源 ID。")

    # 4. Security
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "03 / 身份与授权", "登录只发生一次，授权发生在每一次请求", 4)
    text(s, 0.72, 1.78, 5.8, 0.3, "四道判断，逐层收窄", 10, VIOLET, True)
    checks = [
        ("会话", "HTTP-only Cookie + CSRF，写操作逐请求校验"),
        ("角色", "学生 / 教师 / 管理员决定入口和操作范围"),
        ("课程", "owner 与 course_members 决定可见课程与资料"),
        ("资源", "published / 上传者 / 成员 / 管理员决定可读性"),
    ]
    y = 2.2
    for idx, (name, desc) in enumerate(checks, start=1):
        text(s, 0.76, y, 0.4, 0.3, f"0{idx}", 11, VIOLET, True)
        text(s, 1.18, y - 0.02, 4.9, 0.3, name, 13, NAVY, True)
        text(s, 1.18, y + 0.28, 5.1, 0.5, desc, 9.5, MUTED, spacing=1.2)
        y += 0.92
    text(s, 0.72, 5.95, 6.1, 0.5, "AI 检索只接收当前用户可读的资源 ID；内部调用另带 X-MathHub-Internal-Key。", 9.5, INK, spacing=1.35)
    data = [
        ["能力", "学生", "教师", "管理员"],
        ["浏览课程", "✓", "✓", "✓"],
        ["上传 / 发布", "—", "✓", "✓"],
        ["成员 / 审计", "—", "部分", "✓"],
        ["课程授权", "—", "—", "✓"],
    ]
    table(s, 7.2, 2.0, 5.3, 2.55, data, [1.55, 1.25, 1.25, 1.25])
    line_rect(s, 7.2, 4.85, 5.3, 1.2, PALE_VIOLET, PALE_VIOLET, 0.08, 0)
    text(s, 7.45, 5.05, 4.85, 0.3, "后端测试 151 例", 15, VIOLET, True)
    text(s, 7.45, 5.4, 4.85, 0.5, "覆盖认证、授权、分页边界、错误映射与资源生命周期", 9, INK, spacing=1.3)
    notes(s, "身份验证只是入口。MathHub 把角色、课程成员、资源状态和 AI 检索范围分别校验；前端隐藏入口不等于授权，真正的边界在后端。")

    # 5. Resource pipeline
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "04 / 资源闭环", "从上传到可检索，中间状态都可恢复", 5)
    stages = [
        ("01", "上传", "PDF / DOCX / PPTX\n类型与大小校验"),
        ("02", "解析", "页 / 段落 / 幻灯片\n保留 locator"),
        ("03", "嵌入", "nomic-embed-text\n写入 Chroma"),
        ("04", "发布", "published\n学生可见"),
        ("05", "检索", "按权限取回\n回答带引用"),
    ]
    x = 0.72
    for i, (num, title, sub) in enumerate(stages):
        pill(s, x, 1.72, 2.1, 1.05, num, title, sub)
        if i < len(stages) - 1:
            arrow(s, x + 2.16, 2.12, 0.28)
        x += 2.46
    text(s, 0.72, 2.95, 11.9, 0.3, "失败路径：解析/索引失败 → status=failed + 错误码 → 查看原因 → 重试；撤回后向量不再参与检索。", 9.5, VIOLET, True)
    shot(s, os.path.join(OUT, "assets", "resources-defense.png"), 0.72, 3.35, 6.2, 3.3, "教师资源管理：状态、分页与重试入口")
    text(s, 7.5, 3.42, 5.0, 0.3, "演示资料（开发库）", 10, VIOLET, True)
    text(s, 7.5, 3.78, 5.0, 1.6,
         "双端联调讲义  ·  DOCX\n灵敏度分析与论文结构  ·  PPTX\n线性规划预览验证  ·  PDF\n\n4 份已发布资料 → 9 个可检索片段",
         10.5, INK, spacing=1.5)
    text(s, 7.5, 5.45, 5.0, 0.8, "页面只暴露状态；解析、索引、错误码与重试在后端闭环。", 9, MUTED, spacing=1.35)
    notes(s, "资源管理页展示的状态不只是 UI：上传、解析、分块、嵌入、发布、撤回各有后端状态与审计。解析失败会被标记并可重试，撤回会从检索中移除。演示数据包含 DOCX、PPTX 与 PDF 三种格式。")

    # 6. RAG
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "05 / AI 问答", "先限定可读范围，再让模型回答", 6)
    shot(s, "assistant-citations-1440.png", 0.72, 1.72, 8.35, 4.95, "回答带页码/段落/幻灯片引用，引用可打开原资料")
    text(s, 9.35, 1.78, 3.25, 0.3, "RAG 流水线", 10, VIOLET, True)
    steps = [
        ("1  授权", "检索前传入当前用户可读的已发布资源 ID"),
        ("2  检索", "Chroma 取回相关片段，不跨课程拼上下文"),
        ("3  引用", "页码 / 段落 / 幻灯片编号，回到原文复核"),
        ("4  拒答", "资料不足时明确说明，不编造证据"),
    ]
    y = 2.2
    for name, desc in steps:
        text(s, 9.35, y, 3.2, 0.28, name, 11.5, NAVY, True)
        text(s, 9.35, y + 0.3, 3.2, 0.62, desc, 8.8, MUTED, spacing=1.25)
        y += 0.95
    text(s, 9.35, 6.1, 3.2, 0.4, "本地 qwen2.5:7b + nomic-embed-text；单次生成约 3–40 s", 8, MUTED, spacing=1.25)
    notes(s, "AI 不是先让模型自由回答再找引用；MathHub 先做授权范围裁剪，只把当前用户可读的已发布资源 ID 交给 AI 服务。回答的引用能落到页码、段落或幻灯片。资料不足时会拒答。")

    # 7. Graph
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "06 / 知识图谱", "把概念、算法和资料放进同一张关系网", 7)
    shot(s, os.path.join(OUT, "assets", "graph-defense.png"), 0.72, 1.72, 8.6, 4.95, "Cytoscape 图谱：课程过滤、节点侧栏与关联资料")
    facts = [
        ("6 类节点", "概念 / 算法 / 工具 / 竞赛 / 课程 / 资料"),
        ("5 类关系", "前置 / 使用 / 应用 / 讲授 / 引用"),
        ("回到原文", "节点可关联课程资料，从图谱跳回原文"),
    ]
    y = 2.05
    for title, desc in facts:
        text(s, 9.7, y, 3.0, 0.3, title, 13, NAVY, True)
        text(s, 9.7, y + 0.32, 3.0, 0.62, desc, 9, MUTED, spacing=1.25)
        y += 1.15
    notes(s, "知识图谱把课程中的概念、算法、工具和资料连起来，用于导航而不是替代检索。节点和关系有受控类型，并支持资源关联。")

    # 8. Portal and search
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "07 / 门户与发现", "从首页到搜索，内容都要能被找到", 8)
    shot(s, os.path.join(OUT, "assets", "home-hero.png"), 0.72, 1.72, 7.25, 4.6, "门户首页：品牌、工具、课程与竞赛入口")
    shot(s, "search-1440.png", 8.2, 1.72, 4.35, 2.55, "全局搜索：按课程 / 资料 / 竞赛 / 工具分组")
    text(s, 8.2, 4.55, 4.35, 0.3, "可发现的内容", 9.5, VIOLET, True)
    text(s, 8.2, 4.88, 4.35, 1.35,
         "10 个竞赛 · 4 个工具 · 22 条赛题/论文\n课程与资料按权限检索\n1440 / 768 / 390 三档无横向溢出",
         9.5, INK, spacing=1.45)
    text(s, 0.72, 6.65, 7.3, 0.3, "首页负责“看见”，搜索负责“到达”；两者都不绕过登录与授权。", 9, MUTED)
    notes(s, "门户首页承担发现入口：工具、课程、竞赛和最新资料。搜索按权限分组返回，登录后才能访问。三档宽度都做过溢出检查。")

    # 9. Three workbenches
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "08 / 三种角色", "同一套权限，三种工作台", 9)
    shot(s, "student-dashboard-1440.png", 0.72, 1.72, 6.55, 4.1, "学生：课程、可读资料、AI 会话")
    shot(s, "teacher-feedback-1440.png", 7.6, 1.72, 4.95, 1.95, "教师：资源解析状态、问答反馈")
    shot(s, "admin-courses-1440.png", 7.6, 3.95, 4.95, 1.95, "管理员：账号、审计、课程授权")
    text(s, 0.72, 6.15, 6.5, 0.55, "学生看到的是学习路径；教师看到的是资源与反馈；管理员看到的是账号、审计与授权。", 9.5, MUTED, spacing=1.3)
    notes(s, "三类角色共用同一套后端权限，但首页信息和操作入口不同。学生看课程和 AI；教师管理资源并查看反馈；管理员管理账号、审计和课程授权。")

    # 10. Evidence
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "09 / 工程证据", "把演示变成可重复的回归与可度量的响应", 10)
    s.shapes.add_picture(os.path.join(OUT, "mathhub-evidence.png"), Inches(0.72), Inches(1.66), Inches(11.9), Inches(4.55))
    text(s, 0.72, 6.35, 11.9, 0.3, "本机单机基线 · 业务接口 p95 ≤ 26.5 ms · 首屏 LCP 412–432 ms · CI 覆盖后端测试与前端构建", 9, MUTED)
    text(s, 0.72, 6.7, 11.9, 0.3, "E2E 27 条本地通过；AI 生成耗时不计入上述接口指标。", 8.5, MUTED)
    notes(s, "这一页回答“怎么证明它能工作”。后端 151 例、前端 42 例、E2E 27 条；接口 p95 在 26.5 毫秒以内，首屏 LCP 约 0.43 秒。AI 生成不计入接口 p95。")

    # 11. Deployment
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "10 / 部署与运维", "单机也能交付：数据可备份，服务可恢复", 11)
    stages = [
        ("浏览器", "Vue 3 SPA"),
        ("Nginx", "HTTP :8081"),
        ("Spring Boot", "业务 + 鉴权"),
        ("数据 / AI", "MySQL · Chroma · Ollama"),
    ]
    x = 0.72
    for i, (title, sub) in enumerate(stages):
        line_rect(s, x, 1.85, 2.55, 1.05, WHITE, LINE, 0.1, 1.0)
        text(s, x + 0.2, 2.0, 2.15, 0.28, title, 12, NAVY, True)
        text(s, x + 0.2, 2.36, 2.15, 0.25, sub, 8.5, MUTED)
        if i < len(stages) - 1:
            arrow(s, x + 2.62, 2.28, 0.3)
        x += 3.0
    data = [
        ["运维项", "现状"],
        ["每日备份", "02:30 计划任务，保留 14 天"],
        ["恢复演练", "隔离项目恢复通过，生产未受影响"],
        ["日志", "json-file 20 MB × 5，Nginx 仅记 $uri"],
        ["健康检查", "健康端点 + 容器 healthcheck"],
    ]
    table(s, 0.72, 3.35, 7.2, 2.15, data, [1.55, 5.4])
    line_rect(s, 8.25, 3.35, 4.3, 2.15, PALE_VIOLET, PALE_VIOLET, 0.06, 0)
    text(s, 8.5, 3.58, 3.85, 0.3, "毕设范围", 10, VIOLET, True)
    text(s, 8.5, 3.95, 3.85, 1.2, "单机 HTTP 部署\n备份 / 恢复 / 日志 / 健康检查\n公网 HTTPS、Redis、Prometheus 列为可选未来工作", 9.5, INK, spacing=1.45)
    text(s, 0.72, 5.95, 11.8, 0.5, "取舍：先保证答辩现场可启动、可备份、可恢复；不在毕设窗口引入证书与多实例复杂度。", 9.5, MUTED, spacing=1.3)
    notes(s, "部署保持单机：Nginx、Spring Boot、MySQL、FastAPI、Chroma 与宿主 Ollama。备份计划任务每天 02:30，恢复演练在隔离环境完成。公网 HTTPS、Redis 和 Prometheus 被明确列为可选未来工作，不阻塞毕设。")

    # 12. Demo path
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "11 / 现场演示", "5 分钟走完一条真实学习路径", 12)
    steps = [
        ("01", "学生登录", "进入 DASH-2026 课程"),
        ("02", "打开资料", "预览 / 下载已发布资料"),
        ("03", "提问", "回答带页码或幻灯片引用"),
        ("04", "图谱", "从概念跳到关联资料"),
        ("05", "教师 / 管理员", "上传、发布、审计与授权"),
    ]
    y = 1.82
    for num, title, sub in steps:
        circle = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.75), Inches(y), Inches(0.46), Inches(0.46))
        solid(circle, PALE_VIOLET)
        text(s, 0.75, y + 0.06, 0.46, 0.3, num, 9, VIOLET, True, PP_ALIGN.CENTER)
        text(s, 1.4, y - 0.02, 2.2, 0.3, title, 12, NAVY, True)
        text(s, 3.55, y + 0.01, 3.3, 0.3, sub, 9, MUTED)
        y += 0.78
    shot(s, "course-detail-1440.png", 7.3, 1.72, 5.25, 3.35, "课程详情：资料列表、预览与学习入口")
    text(s, 7.3, 5.3, 5.25, 1.0, "演示账号：audit-student / audit-teacher / admin\n密码见验收清单，不写入 PPT。", 8.5, MUTED, spacing=1.35)
    text(s, 0.75, 6.2, 6.1, 0.5, "演示顺序从学生视角出发，再切到教师与管理员，避免来回跳页。", 9, MUTED, spacing=1.3)
    notes(s, "演示脚本：学生登录 → DASH-2026 课程 → 打开资料 → 提问看引用 → 图谱 → 教师上传/发布 → 管理员审计/授权。演示账号密码不写进 PPT。")

    # 13. Boundaries
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "12 / 边界与下一步", "哪些已经成立，哪些留给下一步", 13)
    text(s, 0.72, 1.8, 5.7, 0.3, "已经成立", 10, MINT, True)
    done = [
        "课程 → 资料 → 检索 → 问答 → 图谱闭环",
        "对象级授权、引用、审计与失败重试",
        "151 / 42 / 27 三层自动化回归",
        "单机部署、备份、恢复演练与日志轮转",
    ]
    y = 2.2
    for item in done:
        text(s, 0.76, y, 0.3, 0.25, "✓", 10, MINT, True)
        text(s, 1.05, y - 0.01, 5.2, 0.32, item, 11, INK)
        y += 0.58
    line = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(6.75), Inches(1.85), Inches(0.012), Inches(3.8))
    solid(line, LINE)
    text(s, 7.1, 1.8, 5.5, 0.3, "下一步", 10, VIOLET, True)
    nexts = [
        "共享会话与限速（Redis）",
        "公网 HTTPS、监控告警",
        "全文检索与相关度排序",
        "OCR、SSE 流式回答",
        "legacy 分页分支清理",
    ]
    y = 2.2
    for item in nexts:
        text(s, 7.14, y, 0.3, 0.25, "↗", 9, VIOLET, True)
        text(s, 7.45, y - 0.01, 5.1, 0.32, item, 11, INK)
        y += 0.55
    text(s, 0.72, 6.35, 11.9, 0.3, "毕设取舍：先保证可演示、可验证、可恢复；复杂部署能力留给后续迭代。", 9.5, MUTED)
    notes(s, "边界要主动说：单实例内存会话和限速、搜索是 LIKE 匹配、公网 HTTPS/Redis/Prometheus 没有做、legacy 分页分支等 D5 指标归零后再删。这些不是遗漏，是范围选择。")

    # 14. Thanks
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(os.path.join(OUT, "cover-bg.png"), 0, 0, prs.slide_width, prs.slide_height)
    text(s, 0.95, 2.0, 9.0, 0.4, "THANK YOU", 10, RGBColor(166, 174, 204), True)
    text(s, 0.95, 2.55, 10.0, 0.8, "谢谢，欢迎提问", 44, WHITE, True)
    text(s, 0.95, 3.65, 9.0, 0.35, "MathHub · 数学建模学习平台", 15, RGBColor(203, 207, 228))
    text(s, 0.95, 5.55, 8.5, 0.8, "可验证的 AI 问答  ·  课程内的资源闭环  ·  从开发到部署的可复现证据", 11, RGBColor(166, 174, 204), spacing=1.5)
    text(s, 0.95, 6.75, 8.5, 0.25, "2026 届毕业设计答辩", 9, RGBColor(146, 156, 190))
    notes(s, "收尾：MathHub 的增量不是再做一个聊天框，而是把课程授权、资料解析、引用回答、图谱导航和工程证据串成一条可复核的路径。谢谢。")

    path = os.path.join(OUT, "MathHub-毕业设计答辩.pptx")
    prs.save(path)
    print("saved", path, "slides:", len(prs.slides))


if __name__ == "__main__":
    build()
