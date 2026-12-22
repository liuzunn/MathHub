# Docker 全栈验收与内容更新记录（2026-12-12）

| 项 | 内容 |
|---|---|
| 目标 | 用 Docker 重新走通生产编排；工具目录加入 SPSS；竞赛栏目补齐 2024–2026；导入课程资料并让 AI 基于资料回答 |
| 环境 | Docker Desktop 29.9.2；`docker-compose.prod.yml`；项目名 `mathhub-accept`；前端 127.0.0.1:8081 |
| 结果 | **统一验收脚本 PASS：81 项检查全部通过**（catalog 14 + course/AI 11 + analysis API 27 + analysis UI 9 + feature UI 20） |

## 1. Docker 栈

- 构建并启动：`docker compose -f docker-compose.prod.yml -p mathhub-accept up -d --build`；
- 容器（Compose 项目名 `mathhub-accept`）：`mathhub-accept-web-1`、`mathhub-accept-backend-1`、`mathhub-accept-ai-service-1`、`mathhub-accept-mysql-1`；
- 镜像：web/backend/ai-service 均为本次构建；MySQL 8.4；Flyway **V1–V8 成功应用**；Compose 已移除固定 `container_name`，并新增 AI/Web 健康检查、`depends_on: service_healthy` 与 `no-new-privileges`；
- AI 容器通过 `host.docker.internal:11434` 使用宿主机 Ollama（`qwen2.5:7b`、`nomic-embed-text`）；
- 卷：`mathhub-accept_uploads`、`mathhub-accept_ai-data`、`mathhub-accept_mysql-data`（独立于旧的 `mathhub-prod_*` 卷）。

### 修复的 Docker 部署缺陷

首次 Docker 上传课件返回 500：后端容器以非 root 用户运行，而命名卷 `/data/uploads` 属于 root，`touch` 被拒绝。

- 新增 `backend/docker-entrypoint.sh`：启动时 `mkdir -p /data/uploads`、`chown -R app:app /data/uploads`，再用 `su-exec app` 降权执行 Java；
- `backend/Dockerfile` 安装 `su-exec`、复制 entrypoint、以 entrypoint 取代直接 `java`；
- 重建后端后上传/发布/报告全部通过。

## 2. 工具目录：加入 SPSS

- 迁移 `V7__catalog_spss_tool.sql`：新增 `tools.slug=spss`，名称「SPSS 统计分析」，分类「数据分析」，官网 IBM SPSS；
- 验证：`GET /api/v1/tools` 返回 5 项且包含 spss；`GET /api/v1/tools/spss` 200；
- UI：`/tools` 页面可见「SPSS」，截图 `docker-latest/tools.png`。

## 3. 竞赛栏目：近三年（2024–2026）

- 迁移 `V8__competition_recent_years.sql`：为全部 10 个已发布竞赛补齐 2024/2025/2026 的 problem 条目，2026 年另为 CUMCM/MCM/MathorCup/APMCM 补论文占位；
- 数据量：2024 problem 11 条（10 竞赛）、2025 problem 14 条（10 竞赛）、2026 problem 10 条（10 竞赛）+ 2026 paper 4 条；
- 验证：`GET /api/v1/competitions` 10 项；逐个检查每项 `years ⊇ {2024,2025,2026}`；
- UI：`/competitions/cmcm` 显示 2024/2025/2026；截图 `docker-latest/competition.png`。

## 4. 课程资料导入与 AI 验证

- 生成 3 份课程资料（`docs/analysis/acceptance/course-materials/`）：
  - `线性规划建模与灵敏度分析.docx`；
  - `数学建模论文写作规范.pptx`；
  - `SPSS问卷数据分析流程.docx`；
- 通过 API 创建课程「数学建模方法与实践（验收课程）」、上传并发布 3 个资源（触发 AI 解析/嵌入/Chroma 索引）；
- 创建学生 `student01` 并加入课程；
- AI 助手三个问题均返回非拒答 + **5 条引用**：
  1. 线性规划建模步骤；
  2. 论文摘要内容；
  3. SPSS 信度/效度检验；
- 证据：`docker-latest/course-import.json`、`docker-latest/assistant.png`。

### 第二轮修复（引用打不开 / 最新资料样式）

- **引用资料**：原来引用直接指向 `/download`，DOCX/PPTX 在浏览器中只会触发下载或空白；现在点击引用打开站内 `ResourcePreviewDialog`，显示引用位置（段落/页/幻灯片）、引用片段，并提供「下载原文件」；PDF/图片可直接内嵌预览，DOCX/PPTX 明确提示下载后查看。
- **最新资料**：首页 `.latest-grid/.latest-card` 缺少样式，卡片曾按行内元素排布；已补网格、卡片边界/悬浮、格式徽标、两行标题截断、课程与日期信息，并做窄屏单列适配。
- 新增 UI 自动检查：最新资料卡片 ≥1 且为 grid 布局；引用弹窗可打开、显示引用位置和引用片段。截图：`docker-latest/home-latest.png`、`citation-preview.png`。

### 第三轮修复（页面锁滚动 / 课件下载 / 课程预览）

- **竞赛详情不能下滑**：根因是 `ResourcePreviewDialog` 挂载到所有详情页时无条件给 `body` 加 `mh-preview-open`（`overflow:hidden`），即使用户没有打开弹窗；现在只在 `resource` 非空时加锁，关闭/切换/卸载时释放。竞赛详情与课程详情均已恢复滚轮滚动。
- **课件下载**：解锁页面滚动后，课程详情中的「下载」按钮可正常触达；Playwright 实测下载 DOCX 成功（`线性规划建模与灵敏度分析`，37,938 B）。
- **课程预览**：新增 `GET /api/v1/resources/{id}/text`（Spring 鉴权，返回解析后的段落/页/幻灯片文本）；`ResourcePreviewDialog` 对 DOCX/PPTX 展示可滚动的「文本预览（由解析结果生成）」；课程详情新增「预览课程」按钮，打开首份可预览资料；竞赛详情中所有带附件的条目也显示「预览」。截图：`docker-latest/course-preview.png`、`competition-scroll.png`、`course-detail.png`。

## 5. 统一验收结果

命令（Docker 栈）：

```powershell
$env:MATHHUB_ADMIN_USER="admin"; $env:MATHHUB_ADMIN_PASSWORD="<本地凭据>";
$env:MATHHUB_STUDENT_USER="student01"; $env:MATHHUB_STUDENT_PASSWORD="<本地凭据>";
powershell -NoProfile -ExecutionPolicy Bypass -File docs/analysis/acceptance/run-acceptance.ps1 \
  -AcceptDir docs/analysis/acceptance/docker-latest \
  -ApiUrl http://127.0.0.1:8081 -WebUrl http://127.0.0.1:8081
```

| 段 | 检查数 | 结果 |
|---|---:|---|
| catalog（SPSS + 竞赛年份） | 14 | PASS |
| course materials + AI | 11 | PASS |
| analysis API | 27 | PASS |
| analysis UI（Playwright） | 9 | PASS |
| feature UI（工具/竞赛/AI 助手/引用预览/最新资料/滚动/课程预览/下载） | 20 | PASS |
| **合计** | **81** | **PASS** |

## 6. 证据

- `docs/analysis/acceptance/docker-latest/acceptance-report.txt`；
- `catalog-result.json`、`course-import.json`、`api-result.json`、`ui-result.json`、`feature-ui.json`；
- 截图：`tools.png`、`competition.png`、`assistant.png`、`ui.png`、`home-latest.png`、`citation-preview.png`、`competition-scroll.png`、`course-preview.png`、`course-detail.png`；
- 下载样本：`courseware-download.docx`；
- 报告：`e2e-report.docx`、`ui-report.docx`。

## 7. 说明与后续

- 本次 Docker 验收使用独立项目名 `mathhub-accept` 与独立卷，未覆盖旧 `mathhub-prod_*` 数据卷；
- 宿主机 Ollama 必须运行；Docker AI 容器通过 host-gateway 访问；
- 验收账号与密码见 `.workbuddy/acceptance-credentials.local.md`（已 gitignore），生产必须更换；
- 所有代码/迁移/脚本/证据已随 Phase 12 交付统一提交并推送到 GitHub（2026-12-22）。
