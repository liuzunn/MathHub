from __future__ import annotations

import os
import xml.sax.saxutils as sx
from PIL import Image, ImageDraw, ImageFont

OUT = r"D:\Codex\Projects\MathHub\docs\defense"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

NAVY = (15, 26, 58)
INK = (31, 42, 68)
MUTED = (107, 114, 128)
VIOLET = (109, 100, 200)
BLUE = (73, 118, 239)
MINT = (47, 125, 79)
LINE = (218, 223, 236)
FOG = (246, 247, 251)
WHITE = (255, 255, 255)
PALE_VIOLET = (241, 239, 255)
PALE_BLUE = (238, 243, 255)
PALE_MINT = (232, 246, 236)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def rounded(draw, box, radius, fill, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def label(draw, xy, text, size=24, bold=False, fill=INK, anchor="la"):
    draw.text(xy, text, font=font(size, bold), fill=fill, anchor=anchor)


def center(draw, box, text, size=24, bold=False, fill=INK):
    x1, y1, x2, y2 = box
    draw.multiline_text(((x1 + x2) / 2, (y1 + y2) / 2), text, font=font(size, bold), fill=fill, anchor="mm", align="center", spacing=8)


def arrow(draw, start, end, color=VIOLET, width=3, head=14):
    x1, y1 = start
    x2, y2 = end
    draw.line((x1, y1, x2, y2), fill=color, width=width)
    import math
    angle = math.atan2(y2 - y1, x2 - x1)
    left = (x2 - head * math.cos(angle - math.pi / 6), y2 - head * math.sin(angle - math.pi / 6))
    right = (x2 - head * math.cos(angle + math.pi / 6), y2 - head * math.sin(angle + math.pi / 6))
    draw.polygon([ (x2, y2), left, right ], fill=color)


def build_architecture():
    W, H = 2400, 1380
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)

    label(d, (70, 42), "MathHub · 系统架构", 54, True, NAVY)
    label(d, (72, 112), "Vue 3 单页应用  /  Spring Boot 3.4  /  FastAPI  /  MySQL 8.4  /  Chroma  /  Ollama", 24, False, MUTED)
    d.line((70, 158, W - 70, 158), fill=LINE, width=2)

    # Client
    rounded(d, (70, 200, 500, 1090), 26, FOG, LINE)
    label(d, (100, 228), "用户侧", 30, True, NAVY)
    rounded(d, (100, 290, 470, 540), 18, WHITE, LINE)
    center(d, (100, 290, 470, 540), "浏览器 SPA\nVue 3 + TypeScript\n学生 / 教师 / 管理员", 25, True, INK)
    rounded(d, (100, 580, 470, 760), 18, WHITE, LINE)
    center(d, (100, 580, 470, 760), "响应式界面\n1440 / 768 / 390\n课程 · 资料 · AI · 图谱", 21, False, MUTED)
    rounded(d, (100, 800, 470, 930), 18, PALE_VIOLET, None)
    center(d, (100, 800, 470, 930), "会话 Cookie + CSRF\n角色路由 / 对象级权限", 20, False, VIOLET)
    rounded(d, (100, 970, 470, 1060), 18, WHITE, LINE)
    center(d, (100, 970, 470, 1060), "演示入口：localhost:5173", 18, False, MUTED)

    # Nginx
    rounded(d, (540, 300, 820, 520), 20, WHITE, LINE)
    center(d, (540, 300, 820, 520), "Nginx\n单机反向代理\n生产 HTTP :8081\n/actuator 仅管理员", 22, True, INK)
    rounded(d, (540, 590, 820, 760), 20, PALE_MINT, None)
    center(d, (540, 590, 820, 760), "开发代理\nVite :5173 → :8080\n内部 AI Key 隔离", 19, False, MINT)

    # Spring Boot
    rounded(d, (860, 200, 1560, 1090), 26, (250, 251, 254), LINE)
    label(d, (895, 232), "Spring Boot 3.4 · Java 21", 31, True, NAVY)
    label(d, (895, 278), "业务边界与会话鉴权", 20, False, MUTED)
    modules = [
        ("认证 / RBAC", "Session · CSRF\n三角色 · 对象级"),
        ("课程与资源", "上传 · 解析 · 发布\n撤回 · 预览 · 分页"),
        ("问答编排", "检索前授权\n引用组装 · 反馈"),
        ("知识图谱", "节点 / 关系\n资料关联"),
        ("管理 / 审计", "账号 · 审计\n课程授权"),
        ("搜索 / 发现", "全局搜索\n最新资料 · 目录"),
    ]
    for i, (title, sub) in enumerate(modules):
        col, row = i % 2, i // 2
        x = 895 + col * 325
        y = 330 + row * 190
        fill = PALE_VIOLET if i == 0 else WHITE
        rounded(d, (x, y, x + 300, y + 160), 16, fill, LINE)
        label(d, (x + 22, y + 26), title, 25, True, INK)
        label(d, (x + 22, y + 78), sub, 18, False, MUTED)
    rounded(d, (895, 950, 1525, 1040), 16, NAVY, None)
    center(d, (895, 950, 1525, 1040), "Spring Security · 方法级 @PreAuthorize · 审计日志", 22, False, WHITE)

    # Data / AI
    rounded(d, (1600, 200, 2330, 1090), 26, FOG, LINE)
    label(d, (1632, 232), "数据与 AI", 30, True, NAVY)
    rounded(d, (1632, 290, 1960, 450), 16, WHITE, LINE)
    center(d, (1632, 290, 1960, 450), "MySQL 8.4\n用户 / 课程 / 资源\n审计 / 图谱", 21, True, INK)
    rounded(d, (1985, 290, 2298, 450), 16, WHITE, LINE)
    center(d, (1985, 290, 2298, 450), "本地文件存储\nPDF / DOCX / PPTX\n随机存储名", 20, True, INK)
    rounded(d, (1632, 490, 2298, 760), 18, PALE_VIOLET, None)
    label(d, (1660, 516), "FastAPI AI Service", 26, True, VIOLET)
    label(d, (1660, 560), "解析 → 分块 → 嵌入 → 检索 → 生成", 20, False, INK)
    label(d, (1660, 606), "页 / 段落 / 幻灯片 locator", 19, False, MUTED)
    label(d, (1660, 650), "内部密钥 X-MathHub-Internal-Key", 19, False, MUTED)
    rounded(d, (1632, 810, 1930, 960), 16, WHITE, LINE)
    center(d, (1632, 810, 1930, 960), "Chroma\n向量库\n持久化索引", 20, True, INK)
    rounded(d, (1955, 810, 2298, 960), 16, PALE_MINT, None)
    center(d, (1955, 810, 2298, 960), "Ollama（宿主）\nnomic-embed-text\nqwen2.5:7b", 19, True, MINT)
    label(d, (1632, 1000), "AI 服务只接受内部密钥；检索前由 Spring 传入可读资源 ID", 18, False, MUTED)

    # Bottom operations band
    rounded(d, (70, 1140, W - 70, 1290), 18, WHITE, LINE)
    label(d, (100, 1170), "运维与证据", 24, True, NAVY)
    label(d, (310, 1175), "每日 02:30 备份 · 恢复演练通过 · 日志 20 MB × 5 · /api/v1/health · CI: mvn test + npm build", 20, False, MUTED)
    label(d, (100, 1225), "边界：单实例内存会话 / 限速；公网 HTTPS、Redis、Prometheus 为可选未来工作", 18, False, MUTED)

    # Arrows
    arrow(d, (470, 380), (540, 380), BLUE, 4)
    arrow(d, (540, 340), (540, 300), BLUE, 4)
    arrow(d, (820, 380), (860, 380), BLUE, 4)
    arrow(d, (820, 600), (860, 600), MINT, 3)
    arrow(d, (1560, 380), (1632, 380), VIOLET, 4)
    arrow(d, (1560, 650), (1632, 650), VIOLET, 4)
    arrow(d, (1781, 730), (1781, 810), MINT, 3)
    arrow(d, (2126, 730), (2126, 810), MINT, 3)
    label(d, (1580, 352), "HTTP / JSON", 16, False, MUTED)
    label(d, (1575, 620), "内部调用", 16, False, MUTED)
    label(d, (1180, 1105), "浏览器 → Nginx → Spring Boot → MySQL / FastAPI → Chroma / Ollama", 18, False, MUTED, "mm")

    # Legend
    d.rounded_rectangle((1840, 1170, 1870, 1188), 4, fill=BLUE)
    label(d, (1878, 1168), "用户请求", 16, False, MUTED)
    d.rounded_rectangle((1990, 1170, 2020, 1188), 4, fill=VIOLET)
    label(d, (2028, 1168), "内部 / 数据", 16, False, MUTED)
    d.rounded_rectangle((2160, 1170, 2190, 1188), 4, fill=MINT)
    label(d, (2198, 1168), "AI / 运维", 16, False, MUTED)

    img.save(os.path.join(OUT, "mathhub-architecture.png"))

    # Editable draw.io source (same logical layout, simplified coordinates)
    nodes = [
        ("client", "用户侧\n浏览器 SPA (Vue 3 + TS)", 60, 200, 420, 300, "#f4f6fb"),
        ("nginx", "Nginx\n反代 :8081 / 开发 :5173", 540, 260, 280, 180, "#ffffff"),
        ("spring", "Spring Boot 3.4\n认证 / 课程 / 问答 / 图谱 / 管理", 860, 200, 700, 780, "#f7f5ff"),
        ("mysql", "MySQL 8.4\n业务与审计数据", 1600, 280, 360, 160, "#ffffff"),
        ("storage", "本地文件存储\nPDF / DOCX / PPTX", 1985, 280, 315, 160, "#ffffff"),
        ("fastapi", "FastAPI AI Service\n解析 / 分块 / 嵌入 / 检索 / 生成", 1600, 500, 700, 240, "#f1efff"),
        ("chroma", "Chroma 向量库", 1600, 810, 300, 150, "#ffffff"),
        ("ollama", "Ollama 宿主\nnomic-embed-text / qwen2.5:7b", 1955, 810, 345, 150, "#e8f6ec"),
    ]
    edges = [
        ("client", "nginx", "HTTP"),
        ("nginx", "spring", "JSON"),
        ("spring", "mysql", "JDBC"),
        ("spring", "storage", "文件"),
        ("spring", "fastapi", "内部 Key"),
        ("fastapi", "chroma", "向量"),
        ("fastapi", "ollama", "生成"),
    ]
    cells = []
    for i, (nid, text, x, y, w, h, fill) in enumerate(nodes, start=2):
        label_text = sx.escape(text).replace("\n", "&lt;br&gt;")
        cells.append(
            f'<mxCell id="{nid}" value="{label_text}" style="rounded=1;whiteSpace=wrap;html=1;fillColor={fill};strokeColor=#d7dbe8;fontSize=13;fontColor=#1f2a44;" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
        )
    for src, dst, label_text in edges:
        cells.append(
            f'<mxCell id="{src}-{dst}" value="{sx.escape(label_text)}" style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;strokeColor=#6d64c8;fontSize=11;fontColor=#6b7280;" edge="1" parent="1" source="{src}" target="{dst}"><mxGeometry relative="1" as="geometry"/></mxCell>'
        )
    xml = (
        '<mxfile host="MathHub" modified="2026-11-09T00:00:00.000Z">'
        '<diagram id="mathhub-architecture" name="系统架构">'
        '<mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="2400" pageHeight="1380" math="0" shadow="0">'
        '<root><mxCell id="0"/><mxCell id="1" parent="0"/>'
        + "".join(cells)
        + '</root></mxGraphModel></diagram></mxfile>'
    )
    with open(os.path.join(OUT, "mathhub-architecture.drawio"), "w", encoding="utf-8") as f:
        f.write(xml)
    print("architecture written")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    build_architecture()
