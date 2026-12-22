# MathHub「AI 智能数据分析」模块 · 现有代码集成勘察

| 项 | 内容 |
|---|---|
| 目的 | 为新增「AI 智能数据分析（类 SPSS 自动统计分析）」给出**基于现有代码证据的最小改动集成蓝图**，本轮不写业务代码 |
| 方法 | 只读勘察当前工作区；行号为文件当前行号；**【假设】** 表示代码未证实、需产品/Lead 确认的前提 |
| 产物 | 仅本文件（`docs/analysis/research/repo-integration.md`）；未改动任何业务代码，未 git commit |
| 核心命题 | 新模块 = 「数据集上传 + 统计计算 + AI 解读」，与现有 RAG 同构：**Spring 决定授权与数据范围，FastAPI 只做计算/生成** |
| 版本快照 | 最新迁移 V5（V1–V5）；Spring Boot 3.4.5/JDK21（`backend/pom.xml:8,15`）；AI Python 3.12（`ai-service/Dockerfile:1`）；前端 Vue3+TS（`frontend/package.json:13-31`） |

## A. 现状 AI 调用链（文字时序图）与授权边界

### A.1 资源发布/索引链

1. 上传：`POST /api/v1/courses/{courseId}/resources`（`ResourceController.java:38-42`，multipart + CSRF + `@PreAuthorize @courseAuthorization.canManageCourse`）→ `ResourceService.upload`（`ResourceService.java:39-59`）：空文件/大小/标题/visibility/扩展名/魔数校验（`:41-46,204-222`）→ `LocalFileStorage.store`（UUID 文件名 + 目录逃逸保护，`LocalFileStorage.java:17-24`）→ 写 `resources`（`status='ready'`、checksum，`ResourceService.java:52-55`）→ 审计 `resource.uploaded`（`:55,202`）。
2. 发布：`POST /api/v1/resources/{id}/publish`（`ResourceController.java:63-65`）→ `ResourceService.runPublish`（`:108-163`）：`ingestion_jobs` 置 running（`:185-190`）→ `AiInternalClient.parse` 手写 multipart（`AiInternalClient.java:24-45`）→ FastAPI `POST /internal/parse`（`main.py:135-146`）：pypdf/python-docx/python-pptx 抽块并保留 locator（`main.py:37-63`）→ 按 1600 字符切块（`main.py:22-24,66-89`）。
3. 索引：`AiInternalClient.index`（`AiInternalClient.java:46-49`）→ `POST /internal/index`（`main.py:149-156`）→ Ollama `/api/embed`（`main.py:92-104`）→ Chroma upsert（`main.py:107-112,153-155`）→ Spring 重写 `resource_chunks`（`ResourceService.java:153-158`）→ `published` + 审计（`:159-161`）。失败记 `PARSE_FAILED/INDEX_FAILED` 并置 `failed`（`:194-201`）；撤回 `ai.deleteResource` + `withdrawn`（`:165-172`）。
4. 问答：`POST /api/v1/chat/sessions/{id}/messages`（`ChatController.java:43-44`）→ `ChatService.ask`（`ChatService.java:57-96`）：会话归属校验（`:58-59`）→ `allowedResources` SQL 唯一定权（`:104-110`）→ `AiInternalClient.retrieve`（`:50-54`）→ `POST /internal/retrieve`（`main.py:159-169`）：embed + Chroma `where resource_id $in allowed`（`:162-164`）→ 命中 `content_hash` 回查 `resource_chunks` 生成引用（`ChatService.java:76-85`）→ `AiInternalClient.generate`（`:55-59`）→ `POST /internal/generate`（`main.py:172-192`）：空上下文直接拒答（`:174-175`），否则 Ollama `/api/chat` + 只用资料回答的系统提示（`:177-181`）→ 落 `chat_messages` + `message_citations`（`ChatService.java:90-94`）→ `AnswerView`（`:95,121`）→ 前端渲染引用与反馈（`AssistantPage.vue:102-141,225-240`）。
5. 前端入口：`/student/assistant` 仅学生（`router.ts:25`，守卫 `guard.ts:9-27`）；导航按角色渲染（`AppHeader.vue:56-66`）。

### A.2 授权边界（谁做决策）

| 决策点 | 归属 | 证据 |
|---|---|---|
| 用户身份/角色/CSRF/会话 | Spring | `SecurityConfig.java:66-110`（`@EnableMethodSecurity` `:29`；`anyRequest().authenticated()` `:87-93`） |
| 资源可见集合（public/owner/member/admin + published） | Spring SQL | `ChatService.java:104-110`；`ResourceAuthorizationService.java:18-21` |
| 课程读/管权限 | Spring bean | `CourseAuthorizationService.java:16-59` |
| 检索范围过滤 | AI 只执行调用方传入的白名单 | `main.py:121,162-164`；`ai-service/README.md:3,18,22` |
| 生成内容/拒答 | AI（仅依据传入 contexts） | `main.py:174-181` |
| 引用（文件/页码） | Spring 用 MySQL chunk 元数据生成 | `ChatService.java:76-85,113` |
| 服务间身份 | 共享 key，非用户身份 | `main.py:31-34`；`AiInternalClient.java:19-23,43`；`docker-compose.prod.yml:36,56` |
| 网络暴露 | AI 仅内网/宿主 loopback | `docker-compose.yml:12-13`；`ai-service/README.md:11` |

### A.3 文档与代码的偏差（蓝图以代码为准）

- 实施文档 `docs/MathHub-实施文档.md:78` 写 `/internal/ingest`，实际是 `/internal/parse` + `/internal/index`（`main.py:135,149`；`ai-service/README.md:16-17`）。
- 实施文档 `:74` 写 `/resources/{id}/download-url`，实际为经授权的流式 `/download`（`ResourceController.java:75-81`）。
- 实施文档 `:88` 写 FAISS/Chroma、500–800 tokens、BGE；实际 Chroma、1600 字符、`nomic-embed-text`（`main.py:22-28`）。
- `resources` 无软删除列（`V1__initial_schema.sql:6`），撤回只是 `status` 更新（`ResourceService.java:165-170`）。

### A.4 对本模块的直接含义

- 统计分析**不需要向量库**：不写 Chroma、不需要 embedding；AI 服务只做「CSV → 统计量 → 解读」。
- 数据集必须挂课程（`course_id`），才能原样复用 `@courseAuthorization` bean 与现有 SQL 授权语义；不要新造一套权限模型。
- AI 服务无用户上下文，Spring 必须先鉴权再把**单个**数据集以 multipart 交给 AI（与 `/internal/parse` 同形）；AI 不回调 MySQL。

## B. 可复用资产清单

| 能力 | 证据 | 新模块用法 | 改造量 |
|---|---|---|---|
| 上传前端校验/FormData/CSRF | `ResourceManagerPage.vue:136-146,187-241` | AnalysisPage 复制上传卡与错误提示 | 页面内 ~80 行 |
| 50MB 三层限制 | `application.yml:12-15`；`nginx.conf:28`（60m）；`main.py:22` | 数据集另设 10MB（见 D.1） | 配置 |
| 随机存储名 + 路径逃逸保护 | `LocalFileStorage.java:17-32` | 直接注入复用，`storage_key` 存新表 | 0 |
| 扩展名/魔数校验 | `ResourceService.java:204-222` | CSV 无魔数 → 改为 UTF-8/BOM 解码 + 表头/行数校验 | 新 service 内 ~40 行 |
| 手写 multipart RestClient | `AiInternalClient.java:24-45`（注释解释 MultipartBodyBuilder 拉入 reactive codecs 导致 NoClassDefFoundError） | 扩展「文件 part + spec 文本 part」 | +22 行 |
| 内部 key 与调用 | `application.yml:34-37`；`AiInternalClient.java:19-23`；`main.py:31-34` | 原样复用，不新增密钥体系 | 0 |
| 统一错误结构 | `ResponseStatusException` + `ApiExceptionHandler.java:66-70,92-95,108-111`；`ApiErrorResponse` | 新服务抛同类异常即可，不改 handler | 0 |
| 分页契约 | `PageQuery.java:11-50`；`PageResponse.java:5-19`；`Pagination-Contract.md:39-44` | 数据集/结果列表复用 legacy/envelope 语义 | 0 |
| 前端分页工具 | `frontend/src/api/pagination.ts:8-35`；`usePagination.ts:37-104` | `pageQuery/pageItems` + 需要时 usePagination | 0 |
| 审计 | `audit_logs`（`V1:19`）；`ResourceService.java:202` | 复制一行 INSERT，动作命名见 D.3 | +4 行 |
| 课程授权 bean | `CourseAuthorizationService.java:16-59` | `@PreAuthorize("@courseAuthorization.canReadCourse(authentication,#courseId)")` | 0 |
| 路由守卫 | `guard.ts:9-27`；测试 `routerGuard.spec.ts` | 新路由 `meta.auth:true`，**不改 guard** | 0 |
| 导航/入口 | `AppHeader.vue:56-66`；`StudentDashboardPage.vue:116-123`；`TeacherDashboardPage.vue:147-150` | 各加 1 行入口 | 3 行 |
| 设计系统 | `tokens.css:1-67`；各页 `dash-*` 结构 | AnalysisPage 只使用 `var(--mh-*)`，不新增主题 | 0 |
| Markdown/KaTeX 渲染 | `answerRenderer.ts:5-7,25-46`（html:false，仅注入 KaTeX） | 渲染 AI 解读（含公式），XSS 安全边界现成 | 0 |
| Ollama 调用与降级 | `main.py:92-104,182-192` | 新 `_chat()` 同模式，失败降级 | +25 行 |
| 限速异常 429 | `ActionRateLimitedException.java:7-17`；`ApiExceptionHandler.java:82-90`；`LoginRateLimiter.java:10-72` | 单用户并发/频率保护可直接复用异常映射 | 0 |
| 测试脚手架 | `TestPrincipals.java:21-42`；`ChatControllerTest.java:33-52`；`assistantPage.spec.ts:13-32` | 新测试照抄同构 | — |
| CI 形状 | `.github/workflows/ci.yml:14-55` | 新单测并入既有 job；AI 测试加独立 job | — |

## C. 最小改动集成方案

### C.0 设计原则

- **同步 MVP**：一次 HTTP 请求完成「读文件 → 统计 → AI 解读」；数据上限 2 万行 × 60 列时 scipy 秒级，Ollama 解读 10–30s。【假设：首期不做异步任务/队列】
- **只支持 CSV**（UTF-8，可含 BOM）：复用标准库 `csv` 解析，避免引入 pandas/openpyxl；Excel 后续再加。【假设：Excel 非首期验收】
- **Spring 是唯一事实源与唯一授权点**；AI 无状态、无 DB、无 Chroma；**解释失败不影响统计结果**（SPSS 类产品的核心是数值结果）。
- 不新增容器/卷/端口/模型，不改反向代理、SecurityConfig、Vite 配置；不加前端图表依赖（`package.json:13-21` 现无图表库，AGENTS.md:7 要求先证必要性）。

### C.1 数据库迁移（新增）

| 文件 | 类型 | 预估行数 | 内容 |
|---|---|---|---|
| `backend/src/main/resources/db/migration/V6__analysis_module.sql` | new | ~70 | 两张表 + 索引，InnoDB/utf8mb4，风格对齐 V1 |

| 表 | 字段（要点） | 理由 |
|---|---|---|
| `analysis_datasets` | id PK；course_id FK courses **NOT NULL**；uploader_id FK users；title VARCHAR(240)；storage_key VARCHAR(512) UNIQUE；mime_type VARCHAR(160)；size_bytes BIGINT；row_count INT；column_count INT；columns_json MEDIUMTEXT；status VARCHAR(20) DEFAULT 'ready'（ready/failed）；created_at/updated_at | 一次上传可跑多次分析；课程外键使授权可原样复用；`columns_json` 让前端不必重新解析文件 |
| `analysis_runs` | id PK；dataset_id FK analysis_datasets；requested_by FK users；analysis_type VARCHAR(40)；params_json TEXT；status VARCHAR(20)（succeeded/failed）；result_json MEDIUMTEXT；interpretation MEDIUMTEXT NULL；model_name VARCHAR(120)；error_code VARCHAR(80)；duration_ms INT；created_at；finished_at DATETIME | 结果固化、可回看/审计/导出；失败保留 error_code；索引 `(dataset_id,created_at)`、`(requested_by,created_at)` |

- 用 `MEDIUMTEXT` 而不是 MySQL JSON 列：V1 无 JSON 列先例（`V1:16` 用 MEDIUMTEXT 存正文），且 JdbcTemplate 读写字符串最省改动。时间统一 UTC（实施文档 `:96`）。
- **不修改 V1–V5**，只追加 V6；生产由 Flyway 启动时执行（`application.yml:22-23`；`Deployment.md:199`）。

### C.2 Spring 新包与端点

| 文件 | 类型 | 预估行数 | 职责 |
|---|---|---|---|
| `backend/src/main/java/org/mathhub/analysis/AnalysisController.java` | new | ~90 | 7 个端点 + 请求 DTO（record 内嵌，遵循 `ChatController.java:48-50` 风格） |
| `backend/src/main/java/org/mathhub/analysis/AnalysisService.java` | new | ~220 | 校验/落盘/入库/授权内的归属判断/调 AI/审计/单用户单飞；View record 内嵌（遵循 `ChatService.java:117-121`） |
| `backend/src/main/java/org/mathhub/ai/AiInternalClient.java` | modify | +22 | 新增 `analyze(...)`：multipart「spec 文本 part + file part」，沿用 `:29-45` 的 byte[] 拼装 |
| `backend/src/main/resources/application.yml` | modify | +3 | `mathhub.analysis.max-file-bytes/max-rows/max-columns` |

端点契约（新）：

| Method | Path | 鉴权 | 请求 | 响应 |
|---|---|---|---|---|
| POST | `/api/v1/courses/{courseId}/analysis/datasets` | `@courseAuthorization.canReadCourse` | multipart：title + file（CSV） | DatasetView |
| GET | `/api/v1/courses/{courseId}/analysis/datasets` | 同上 | page/size（`PageQuery.parse`，沿用 `ChatController.java:28-37`） | legacy 数组或 `{items,total,page,size}` |
| GET/DELETE | `/api/v1/analysis/datasets/{id}` | 读：canRead(`dataset.course_id`)；删：canManage 或本人 | — | DatasetView / 204 |
| GET | `/api/v1/analysis/datasets/{id}/download` | canRead | — | 流式 CSV（照 `ResourceController.java:75-81`） |
| POST | `/api/v1/analysis/datasets/{id}/runs` | canRead | `{analysisType:"auto"/"descriptive"/"t_test"/"anova"/"correlation"/"chi_square"/"regression", params:{groupColumn?,valueColumns?,alpha?}}` | RunView（含 result） |
| GET | `/api/v1/analysis/runs/{id}` | 经 run.dataset.course_id canRead | — | RunView |
| GET | `/api/v1/analysis/datasets/{id}/runs` | canRead | page/size | 列表 |

- 无需新建授权 bean：直接用已注册的 `@courseAuthorization`（`CourseAuthorizationService.java:8,16-35`）+ 表内 `uploader_id` 做本人删除判断；所有新端点默认被 `anyRequest().authenticated()` 保护（`SecurityConfig.java:93`）。
- `AnalysisService.run`：先用 `SELECT r.course_id FROM analysis_datasets` 取课程，再 `@PreAuthorize` 已在控制器完成；服务内用 `ConcurrentHashMap` 做「同一用户同时只跑 1 个」的单飞保护，超限抛 `ActionRateLimitedException`（复用 `ApiExceptionHandler.java:82-90` 的 429 映射）；解释失败仍返回已算出的统计结果。

### C.3 AI 服务（新增端点，不碰检索）

| 文件 | 类型 | 预估行数 | 内容 |
|---|---|---|---|
| `ai-service/app/internal_auth.py` | new | ~10 | 把 `require_service_key` 从 `main.py:31-34` 抽出，避免 main↔analysis 循环导入 |
| `ai-service/app/analysis.py` | new | ~220 | `POST /internal/analyze`：multipart file + Form spec；env 上限 `AI_ANALYSIS_MAX_BYTES/ROWS/COLS`（照 `main.py:22-28` 的 env 模式）；纯函数 `parse_csv/descriptives/run_tests/interpret`；scipy 计算；Ollama 解读失败返回 `interpretation:null + interpretation_error` |
| `ai-service/app/main.py` | modify | ±6 | 删 `:31-34` 改为 import + `app.include_router(analysis_router)` |
| `ai-service/requirements.txt` | modify | +2 | `numpy>=2.1,<3`、`scipy>=1.14,<2`（不加 pandas；CSV 用 stdlib `csv`） |
| `ai-service/tests/test_analysis.py` | new | ~110 | 与 `test_parser.py:1-46` 同构的 unittest |

- 统计范围（首期）：描述统计（n/缺失/均值/标准差/最值/四分位）、两样本 t（Welch）、单因素 ANOVA、Pearson/Spearman 相关、卡方（列联表）、OLS 线性回归（系数/SE/t/p/R²/调整 R²）、Shapiro 正态性；`auto` 按列类型推荐方法（1 数值→描述；2 数值→相关+回归；数值+分组→t/ANOVA）。
- 解读 prompt 只发送**已算出的统计结果 JSON（列名+汇总值）**，不回传原始行；系统提示沿用 `main.py:179` 的「只依据给定内容、不编造、简体中文纯文本」约束，并声明「AI 解读仅供参考」。
- 端点响应（新契约，AI→Spring）：`{row_count, columns:[{name,type,missing}], analyses:[{type,method,variables,statistic,p_value,effect_size,detail,warnings}], interpretation, interpretation_error, model, warnings}`。
- 无新 Ollama 模型：解读复用 `OLLAMA_CHAT_MODEL`（`main.py:177`），embedding/Chroma 完全不参与。

### C.4 前端

| 文件 | 类型 | 预估行数 | 内容 |
|---|---|---|---|
| `frontend/src/pages/AnalysisPage.vue` | new | ~420 | 上传卡（仿 `ResourceManagerPage.vue:187-241`）+ 数据集列表 + 方法/列选择 + 结果表 + AI 解读（`renderAnswer`）+ 错误/空态；样式只用 `var(--mh-*)` |
| `frontend/src/router.ts` | modify | +1 | `/analysis`，`meta:{auth:true}`（学生/教师/管理员均可） |
| `frontend/src/components/AppHeader.vue` | modify | +1 | 主导航「数据分析」 |
| `frontend/src/pages/StudentDashboardPage.vue` | modify | +1 | 快速入口（`:116-123` 同排 `dash-quick`） |
| `frontend/src/pages/TeacherDashboardPage.vue` | modify | +1 | 工作台入口（`:147-150` 同排） |
| `frontend/src/pages/AdminDashboardPage.vue` | modify | +8 | `actionLabel`（`:254-277`）、`targetLabel`（`:278-281`）、datalist/筛选（`:377-393`）补分析动作 |
| `frontend/tests/analysisPage.spec.ts` | new | ~130 | fetch stub 上传 + 运行 + 渲染断言（仿 `assistantPage.spec.ts:13-46`） |

- 不新增 `src/api/analysis.ts`：现有代码只有 `api/pagination.ts`，各页面自带 fetch+CSRF（`AssistantPage.vue:30-44`、`ResourceManagerPage.vue:136-146`）；本轮沿用该风格，等未来统一抽 `apiClient`（见 G）。
- 不新增图表库：结果用表格 + 原生 SVG/CSS，或首期只表格。【假设：视觉验收只要求可读表格】

### C.5 配置项

| Key | 默认 | 位置 | 说明 |
|---|---|---|---|
| `mathhub.analysis.max-file-bytes` | 10485760（10MB） | `application.yml` + `ANALYSIS_MAX_FILE_BYTES` | 低于资源上传 50MB（`application.yml:12-15`），防止大 CSV 阻塞请求 |
| `mathhub.analysis.max-rows` | 20000 | 同上 | 与 AI 侧一致，超限 400 |
| `mathhub.analysis.max-columns` | 60 | 同上 | 防宽表/恶意表头 |
| `AI_ANALYSIS_MAX_BYTES/ROWS/COLS` | 同默认 | `ai-service/app/analysis.py` env | 不强制写 compose；需要覆盖时再加 |
| `ANALYSIS_MAX_FILE_BYTES` | 10485760 | `.env.example` + `docker-compose.prod.yml` backend env | 生产可调；`docker-compose.yml` 只跑 ai+mysql，无需改 |

### C.6 必须修改的既有文件（共 8 处，其余全为新增）

| # | 文件 | 改动 | 行数 |
|---|---|---|---|
| 1 | `backend/src/main/java/org/mathhub/ai/AiInternalClient.java` | + `analyze()` 方法（手写 multipart） | +22 |
| 2 | `backend/src/main/resources/application.yml` | + `mathhub.analysis` 三项 | +3 |
| 3 | `ai-service/app/main.py` | 抽 key 依赖 + include_router | ±6 |
| 4 | `ai-service/requirements.txt` | + numpy/scipy | +2 |
| 5 | `frontend/src/router.ts` | + 1 路由 | +1 |
| 6 | `frontend/src/components/AppHeader.vue` | + 1 导航 | +1 |
| 7 | `frontend/src/pages/AdminDashboardPage.vue` | 审计标签/对象/候选 | +8 |
| 8 | `.github/workflows/ci.yml` | + `ai-tests` job | +18 |
| 可选 | `StudentDashboardPage.vue`/`TeacherDashboardPage.vue`、`.env.example`、`docker-compose.prod.yml` | 各 +1~2 行入口/配置 | +5 |

**明确不改**：`SecurityConfig.java`、`ChatService/ChatController`、`ResourceService/ResourceController`、`LocalFileStorage.java`、`V1–V5`、`docker-compose.yml`、`frontend/nginx.conf`、`vite.config.ts`、`package.json`、`pom.xml`、`tokens.css`、既有测试文件。

### C.7 新增链路（上传与运行）

1. 浏览器 multipart → `AnalysisController.upload` → `canReadCourse` → `AnalysisService`：大小/UTF-8/表头/行数校验 → `LocalFileStorage.store` → INSERT `analysis_datasets` + 审计。
2. 浏览器 `POST .../runs` → `canReadCourse` + 单飞保护 → 读文件 → `AiInternalClient.analyze`（multipart：spec + file）→ FastAPI `/internal/analyze` → stdlib csv → numpy/scipy → Ollama 解读（可降级）→ JSON。
3. Spring 落 `analysis_runs`（result_json/interpretation/model/duration/error）→ 审计 → 返回 RunView。
4. 前端渲染结果表 + AI 解读（`renderAnswer`），可回看历史、下载原 CSV、重跑。

### C.8 工作量估算

| 区域 | 新增 | 修改 |
|---|---|---|
| 迁移 | ~70 | 0 |
| Spring | ~310（Controller 90 + Service 220） | +25 |
| AI 服务 | ~340（analysis 220 + auth 10 + 测试 110） | +8 |
| 前端 | ~550（页面 420 + 测试 130） | +12 |
| CI/配置/文档 | ~20 | +5 |
| 合计 | **~1,290 行** | **~50 行** |

## D. 数据与安全

### D.1 数据集上传限制（三层一致）

| 层 | 限制 | 证据 |
|---|---|---|
| 浏览器 | 扩展名 `.csv`、≤10MB、UTF-8/BOM 提示 | 仿 `ResourceManagerPage.vue:187-204` |
| Spring | `file.getSize() > max-file-bytes` → 413；行/列超限 → 400；非 CSV → 415；空文件/空表头/重复表头 → 400 | 仿 `ResourceService.java:40-49` |
| AI | `AI_ANALYSIS_MAX_BYTES/ROWS/COLS`；超限 413/422；解析异常 422 | 仿 `main.py:137-145` |
| 全局 | multipart 50MB/52MB 与 Nginx 60m 保持不动 | `application.yml:12-15`；`nginx.conf:28` |

- 格式：CSV（逗号分隔，UTF-8，允许 BOM）；首行表头唯一、非空；至少 1 个可解析数值列；单元格仅作为文本，不做公式求值；拒绝 `.xlsx/.xls`、压缩包、二进制混入。GB18030 fallback 缓做（Windows Excel 常导出 GBK，风险见 F）。
- 大小选择理由：类 SPSS 教学数据通常 <5MB；10MB/2 万行把 `RestClient` 请求体与 scipy 计算控制在秒级，远低于现有 50MB 资源上限。

### D.2 课程/资源授权矩阵

| 操作 | 规则 | 复用证据 |
|---|---|---|
| 上传数据集 | 课程可读者（学生本人/成员/教师/管理员），上传者记录为本人 | `CourseAuthorizationService.java:16-35` |
| 查看/运行/下载 | 数据集所属课程可读 | 同上 + 表内 `course_id` |
| 删除数据集 | 上传者本人，或课程管理者（教师/管理员） | `CourseAuthorizationService.java:37-59` + `uploader_id` |
| 跨课程 | 一律 404（不泄露存在性，沿用 `ResourceAuthorizationService.java:14-16` 的 NOT_FOUND 风格） | 同上 |

- 复用 `@PreAuthorize` 方法级鉴权（`SecurityConfig.java:29`）；新写端点即使漏注解也默认要求登录（`:93`），但对象级授权必须显式写。

### D.3 审计动作命名（沿用 `<entity>.<verb>` 现状）

| action | target_type | 触发 | 管理台标签需加 |
|---|---|---|---|
| `analysis.dataset.uploaded` | `analysis_dataset` | 上传成功 | 上传数据集 |
| `analysis.dataset.deleted` | `analysis_dataset` | 删除成功 | 删除数据集 |
| `analysis.run.created` | `analysis_run` | 运行结束（成功/失败都记；error_code 入 result 行） | 创建统计分析 |

证据：现有动作 `resource.uploaded/published/withdrawn/retry`（`ResourceService.java:55,124,161,170`）、`user.profile.updated`（`ProfileService.java:70`）；前端标签表 `AdminDashboardPage.vue:254-277`、对象类型 `:278-281,384-392`。`audit_logs` 只有单一 `target_id`（`V1:19`），所以 run 与 dataset 分两条动作而不是一条复合目标。

### D.4 PII 与保留期

- 数据集可能含学生成绩/名单：UI 上传须知明确「请勿上传未脱敏个人敏感信息」；AI 解读 prompt 只送**列名 + 聚合统计量**，不送原始行（本地 Ollama，但 prompt 仍按敏感处理，不进日志）。
- 日志纪律：业务代码不打印数据内容；`ApiExceptionHandler.java:102-106` 只记异常栈；校验错误用静态中文消息，禁止把单元格值拼进异常。
- 保留期：【假设 90–180 天】由运维清理；首期提供手动删除（删除 DB 行 + 删文件）。注意删除后**备份里仍有**（`backup.ps1:11-13` 打包 uploads 卷），需在验收边界中写明。
- 导出（后续）：CSV 公式注入（`= + - @` 开头）需前缀 `'`；当前只返回 JSON/表格，无此风险但仍应写测试。

### D.5 内部 key、文件位置与网络

- 服务间仍用 `X-MathHub-Internal-Key`（`main.py:31-34`；`AiInternalClient.java:43`）；不新增第二个密钥、不做用户级 token 透传。
- 文件落盘复用 `UPLOAD_STORAGE_PATH`（本地 `./var/uploads`，生产 `/data/uploads` → `mathhub-prod_uploads` 卷；`application.yml:38-40`；`docker-compose.prod.yml:57-58,67-68`；`Deployment.md:33-35`），**不新增 Docker 卷**，备份自动覆盖（`backup.ps1:11-13`）。
- 下载永远经 Spring 流式代理 + `canReadCourse`，绝不暴露 `storage_key`/目录；存储名随机 UUID 且 normalize 防逃逸（`LocalFileStorage.java:17-29`）。
- AI 仍只绑定 loopback/内网（`docker-compose.yml:12-13`），浏览器不直连 8000。

## E. 测试与 CI 接入

### E.1 新增测试

| 文件 | 层 | mock 方式 | 关键用例 | 预估 |
|---|---|---|---|---|
| `backend/src/test/java/org/mathhub/analysis/AnalysisControllerTest.java` | `@WebMvcTest` 切片 | `@MockitoBean AnalysisService` + `@Import({SecurityConfig.class,ApiExceptionHandler.class})`，`TestPrincipals.stubSessionRefresh`（照 `ChatControllerTest.java:33-52`） | 匿名 401；上传 200/413/415；列表 legacy 数组与 envelope；缺 CSRF 403（照 `ResourceControllerTest.java:230-238`）；run 参数校验 400；非本课程 404/403 | ~200 |
| `backend/src/test/java/org/mathhub/analysis/AnalysisServiceTest.java` | 纯单元（无 Spring/DB） | Mockito `JdbcTemplate`+`LocalFileStorage`+`AiInternalClient`（照 `ResourceServiceTest.java:33-56`） | 10MB/行数/表头校验；删除归属；run 落库+审计；AI 抛错→failed+error_code；解读 null 仍 succeeded；单飞→`ActionRateLimitedException` | ~180 |
| `ai-service/tests/test_analysis.py` | 纯函数 unittest（照 `test_parser.py:1-46`） | 合成 CSV 字节；`interpret` 用 `unittest.mock.patch` 置空，**不连 Ollama/Chroma** | 描述统计已知值；t 检验/ANOVA/相关/回归已知结果；空表/重复表头/超行数；interpretation 失败降级 | ~110 |
| `frontend/tests/analysisPage.spec.ts` | Vitest + jsdom | `vi.stubGlobal('fetch')` 按 URL 分派（照 `assistantPage.spec.ts:13-32`） | 上传成功提示；run 后渲染统计表+解读；429/500 notice；空态 | ~130 |

### E.2 怎么 mock（不依赖 MySQL/Ollama/Chroma）

- 后端切片测试不启动数据源与 Flyway（`@WebMvcTest` 只装 MVC 切片，照 `ChatControllerTest.java:33-35`，README:86）。
- 服务测试全部 Mockito，`JdbcTemplate` 断言 SQL/参数（照 `ResourceServiceTest.java:58-89`），不引入 H2/Testcontainers。
- AI 测试只测纯函数；`interpret` 被 patch，或 `spec` 传 `interpret:false` 跳过 Ollama；`app.main` 的 chromadb 是懒加载（`main.py:107-112`），测试不触发。
- 前端只用 fetch stub，不启后端。

### E.3 命令

| 层 | 命令 | 现状/说明 |
|---|---|---|
| 后端 | `cd backend; mvn -B test` | CI 既有（`ci.yml:28-29`），当前 151 例基线（`Acceptance-Checklist.md:492`） |
| 前端单测 | `cd frontend; npm run test:unit` | CI 既有（`ci.yml:46-47`） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc -b && vite build`（`package.json:8`；`ci.yml:48-49`） |
| AI | `cd ai-service; python -m unittest discover -s tests -v` | 本地需先装依赖（`ai-service/README.md:28-31`）；镜像内命令见 `Acceptance-Checklist.md:546-548` |
| E2E（可选） | `cd frontend; npm run test:e2e` | 需运行栈+账号（`ci.yml:57-84`；README:37-49） |

### E.4 CI 接入

- `.github/workflows/ci.yml` 增加 `ai-tests` job（~18 行）：`python-version: '3.12'`、`pip install "fastapi>=0.115,<1" "python-multipart>=0.0.20,<1" numpy scipy pypdf python-docx python-pptx`、`python -m unittest discover -s ai-service/tests`（或 `pip install -r ai-service/requirements.txt`，但 chromadb 会明显拖慢 CI，建议显式最小集）。
- 既有 backend/frontend job 自动覆盖新测试，无需改 job 名；不设 `services:`（无 MySQL/Ollama 需求，`ci.yml` 现状即如此）。

## F. 风险与坑

| # | 风险 | 证据 | 缓解 |
|---|---|---|---|
| 1 | Spring RestClient multipart 坑：`MultipartBodyBuilder` 拉入 reactive codecs → `NoClassDefFoundError` | `AiInternalClient.java:24-28` | 继续手写 byte[] multipart；**不新增** spring-webflux；给「文本 part」同样字段头并转义文件名（`:31`） |
| 2 | 手写 multipart 的边界/编码/空值 | `AiInternalClient.java:32-44` | 单测覆盖中文 filename、含 `"`/`\r\n` 的 spec；`Map.of` 不允许 null → spec 必有值（空对象 `{}`） |
| 3 | 三处大小限制不一致（50MB/52MB/60m） | `application.yml:12-15`；`nginx.conf:28`；`main.py:22` | 数据集单独 10MB 并在 UI/服务/AI 三处一致；不改全局 multipart 以免影响资源上传达标 |
| 4 | RestClient 未显式设置读写超时 | `AiInternalClient.java:19-23`（仅 baseUrl） | 本轮由 AI 侧控制 ≤180s（同 `main.py:185`），Nginx 300s 兜底（`nginx.conf:47`）；不在 Spring 全局加超时以免影响 chat |
| 5 | Vite 只代理 `/api` | `vite.config.ts:6-12` | 分析页面只走 `/api/v1/**`；浏览器绝不直连 AI（8000 仅 loopback，`docker-compose.yml:12-13`） |
| 6 | Docker 卷/备份 | 复用 `mathhub-prod_uploads`（`docker-compose.prod.yml:67-68`；`backup.ps1:11-13`） | 不新增卷；`down -v` 会删卷（`Deployment.md:426`），验收演示禁止 `-v` |
| 7 | Ollama 不可用 | embed/generate 抛 503（`main.py:99-103,187-191`） | 统计结果先算、解读 try/except 降级为 null；前端显示「AI 解读暂不可用」；不因解读失败丢结果 |
| 8 | Python 依赖缺失 | `requirements.txt:1-7` 无 numpy/pandas/scipy | 只加 numpy+scipy（BSD，Python 3.12 有 wheel，`Dockerfile:1`）；不加 pandas；更新 `THIRD_PARTY_NOTICES.md`；镜像增大约数十 MB |
| 9 | CSV 编码/分隔符 | 现有上传只处理 PDF/DOCX/PPTX（`ResourceService.java:45`） | UTF-8+BOM 优先；解码失败 422 并提示另存为 UTF-8；GB18030 fallback 列入后续 |
| 10 | Flyway 纪律 | 最新 V5（`V5:1-3`）；启动自动迁移（`application.yml:22-23`） | 只加 V6，不改历史迁移；升级前备份（`Deployment.md:199`）；本地 dev 库若手工改过需 `flyway repair` |
| 11 | CPU/超时/并发 | 无分析类限流现状；`LoginRateLimiter` 单实例内存（`:10-13`） | 2 万行上限 + 单用户单飞 + 429；多实例前不承诺横向扩展（与 B5 边界一致） |
| 12 | AI 解读幻觉/越权提示注入 | 现有 prompt 已声明忽略资料内指令（`main.py:179`） | prompt 只喂统计 JSON，明确「只能解释已给数值」；回答标注仅供参考；不做权限判断 |
| 13 | 结果过大/前端卡顿 | `analysis_runs.result_json` MEDIUMTEXT | 限制列数/分析数，结果 JSON ≤256KB；超限截断 warning |
| 14 | 导入既有页面时复制 fetch/CSRF 逻辑走样 | `AssistantPage.vue:30-44` 与 `ResourceManagerPage.vue:136-146` 已重复 | 本轮照抄并加测试；抽公共 client 列入 G 的后续重构 |

## G. 结论：为什么这是最小改动

- **服务拓扑零变化**：复用 Spring 业务 API、FastAPI AI 服务、MySQL、uploads 卷、Ollama、内部 key 与 Nginx/Vite 代理；不新增容器/卷/端口/模型/认证体系。AI 统计不需要 Chroma（`main.py:159-169` 的检索链完全不参与）。
- **授权零新模型**：数据集挂 `course_id`，直接复用 `@courseAuthorization` bean（`CourseAuthorizationService.java:16-59`）与「Spring 定范围、AI 只计算」边界（A.2），符合 AGENTS.md:5「Preserve the Spring authorization boundary around internal AI calls」。
- **复用度极高**：上传/存储/分页/错误/审计/前端样式/测试脚手架全部有现成先例（B 节），真正的新代码集中在「统计引擎 220 行 + 页面 420 行 + 两张表」。
- **既有文件只动 8 处约 +50 行**，且每处都是加法；V1–V5、Security、Chat/Resource 主流程、compose/nginx/vite/包依赖都不动。
- 按 AGENTS.md:12「Preserve API 与数据库契约；必要变更先文档」，**本文件即新端点/新表/审计动作的变更提案**，实现前应先被 Lead/评审确认。

### G.1 后续「重构」应抽的公共能力

| 能力 | 现状痛点 | 抽取目标 |
|---|---|---|
| 前端 API 客户端 | CSRF+fetch 在 `AssistantPage.vue:30-44`、`ResourceManagerPage.vue:136-146`、新页面重复 | `frontend/src/api/client.ts`（credentials、csrf、错误消息、FormData） |
| 上传校验 | 页面里硬编码 50MB/扩展名（`ResourceManagerPage.vue:187-188`） | `useFileUpload` composable + 服务端统一 validator |
| 后端内部 AI 传输 | multipart 手写在 `AiInternalClient.java:29-45`，再加 analyze 会更长 | `InternalAiTransport`（multipart builder + key header + 错误映射） |
| AI 服务内部鉴权/Ollama | `require_service_key` 在 `main.py:31-34`；Ollama 调用重复 `:92-104,182-192` | `internal_auth.py`（本轮已抽）+ `ollama_client.py` |
| 统计分析引擎 | 统计与 HTTP 路由同文件 | `analysis/engine.py` 纯函数 + `analysis/router.py`，便于单测/换库 |
| 审计动作注册表 | 后端字符串 + 前端两处 map 手工同步（`AdminDashboardPage.vue:254-281`） | 统一 action 常量/枚举 + 前端单一 label 表 |
| 长任务 | 同步请求占用连接 | Redis/DB 队列 + 轮询（与 B5 之后的基础设施一起做） |
| 限速/会话 | `LoginRateLimiter.java:10-13` 单实例 | 共享存储（B5 既有待办） |

### G.2 本轮坚决不动（边界）

- `SecurityConfig.java`、JWT/会话/CSRF 方案、`ApiExceptionHandler` 既有映射语义。
- `ChatService/ChatController`、`ResourceService/ResourceController`、`LocalFileStorage`、`/internal/parse|index|retrieve|generate` 的协议与字段。
- V1–V5 迁移、`database/MathHub-schema.sql`（未与 Flyway 联动，见 `database/MathHub-schema.sql:1-3`，不要顺手改）。
- `docker-compose.yml`、`frontend/nginx.conf`、`vite.config.ts`、`pom.xml`、`package.json`（不新增依赖；scipy 只进 AI 镜像）。
- 既有测试与 CI 的 backend/frontend job 名与命令；现有页面视觉与 `tokens.css`。

### G.3 验收记录建议

按 `docs/Acceptance-Checklist.md:453-527`（Phase 11 B4 节）的格式新增一节：**交付范围 / 契约实测 / 测试与构建 / 边界 / 提交**；命令沿用附录 A（`:528-548`）。建议验收列：10MB 上限、非法 CSV、跨课程 404、AI 降级仍出统计结果、审计三条动作可检索、备份含数据集文件。
