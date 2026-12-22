# MathHub 产品与技术实施文档

版本：1.0（2026-11-04）  
适用对象：毕设作者、Codex 开发协作、指导教师

## 1. 项目概述与范围

MathHub 是面向高校数学建模课程与学科竞赛的学习服务平台。MVP 聚焦可演示且可验收的闭环：教师发布课程资源并维护知识条目；学生检索资源、浏览竞赛与工具、向带出处的 AI 助手提问；平台展示知识关系。MVP 不训练模型、不托管商业软件安装包、不承诺自动生成可靠论文。默认单校单部署，账号由管理员或教师创建/导入，暂不接统一身份认证。

### 目标与指标

- 学生能在首页进入课程、竞赛、工具与 AI 助手；主要页面桌面和移动端可用。
- 教师能上传 PDF/PPTX/DOCX，查看解析状态、发布/撤回资源。
- 对已索引资料提问，回答显示引用文件和页码/幻灯片；无依据时明确说明未检索到。
- 首期用关系表表达知识图谱，Cytoscape 可视化；Neo4j 为后续可替换选项。
- 本地 RTX 4060 仅用于推理和开发验证；模型量化、上下文和并发受控，不进行训练。

### 角色与授权

访客：浏览公开首页、工具与公开竞赛信息。学生：查看已发布课程资源，参加课程/项目，使用 AI；仅看本人数据。教师：管理授权课程、资源、竞赛资料与知识条目，查看课程范围内学习概况。管理员：用户/角色、字典、全站配置与审计。后端每个请求做对象级授权；前端隐藏按钮不构成授权。

## 2. 功能需求与优先级

### MVP（必须）

1. 登录、退出、角色路由、用户资料和管理员用户管理。
2. 门户首页：动态但克制的渐变/网格背景、搜索入口、工具横向滚动卡片、精选课程和竞赛。
3. 课程目录/详情、教师课程管理、资源上传/发布/撤回/下载；文件元数据、权限和解析状态。
4. 竞赛列表/详情、赛题/优秀论文资源条目；工具目录、详情和官方链接（不存安装包）。
5. 知识点、算法、工具、课程、竞赛、资源实体及关系维护；图谱浏览和详情抽屉。
6. AI 助手：基于已发布且用户有权访问的资料进行 RAG；流式或普通响应、来源引用、反馈、会话记录。
7. 文件解析与索引任务状态、失败重试、日志和基本审计。

### 第二阶段（可选）

竞赛组队项目空间、任务/里程碑、团队资料；学习进度与教师统计；知识图谱编辑器；Redis 缓存/队列；Neo4j；学校统一认证；模型服务迁至云 GPU；更丰富的题目推荐与学习路径。

## 3. 关键用户旅程

学生：登录→首页工具/课程入口→课程详情查看已发布课件→AI 输入问题→检索授权语料→查看带页码引用→打开原资源核对→提交有用/无用反馈。

教师：登录工作台→选择所教课程→上传课件并填写标题/可见范围→后台抽取文本、切块、嵌入→教师检查状态并发布→关联知识点/算法→学生可检索和问答→需要时撤回，撤回后检索过滤立即生效。

管理员：创建教师/学生账号→分配角色和课程关系→处理违规内容/审计→备份恢复演练。

## 4. 系统架构

```mermaid
flowchart LR
  B[浏览器 Vue 3] -->|HTTPS / JSON| API[Spring Boot 业务 API]
  API --> DB[(MySQL)]
  API -.可选缓存.-> R[(Redis)]
  API --> AI[FastAPI AI 服务]
  API --> FS[文件存储 本地卷或对象存储]
  AI --> FS
  AI --> V[(FAISS 或 Chroma 向量索引)]
  AI --> O[Ollama 小型 Qwen 模型]
  AI --> E[BGE Embedding]
```

前端只访问 Spring Boot；业务 API 负责身份、授权、事务、元数据。FastAPI 只接受内网服务调用，执行解析、切块、嵌入、检索与生成；不自行决定用户权限，Spring 传入允许的 resource/chunk 范围。MVP 可用 MySQL 中的 ingestion_job 轮询任务；任务量增加后再引入 Redis 队列。向量索引按文档/分片元数据保存，MySQL 是权限和业务元数据事实源。文件存储需校验 MIME、扩展名、大小和恶意内容；本地开发用目录卷，部署可换 S3 兼容存储。

### 模块边界

- web：Vue 页面、路由守卫、API 客户端、图表组件。
- business-api：Spring Boot 模块（auth、users、courses、resources、competitions、tools、graph、chat、analysis、admin）。`analysis` 负责数据集元数据、对象级授权、文件落盘、运行记录与报告下载；数据集分析调用 AI 服务，原始行不进入 LLM。
- ai-service：FastAPI（ingest、retrieve、generate、analysis、health）；`analysis` 提供 profile / run / report / methods 内部端点，只做确定性统计与报告生成，不判断用户权限、不读 MySQL。模型适配器与向量库适配器隔离。
- persistence：MySQL migration/SQL；Redis 非必需。

## 5. API 边界（/api/v1）

认证：POST /auth/login、POST /auth/refresh、POST /auth/logout、GET /me。
课程：GET /courses、GET /courses/{id}、POST /courses（教师）、PUT /courses/{id}、GET /courses/{id}/resources。
资源：POST /resources（multipart）、GET /resources/{id}、GET /resources/{id}/preview（PDF/图片内嵌预览）、GET /resources/{id}/text（已解析文本预览）、POST /resources/{id}/publish、POST /resources/{id}/withdraw、GET /resources/{id}/download-url。
竞赛/工具：GET /competitions、GET /competitions/{id}；GET /tools、GET /tools/{slug}。
知识：GET /graph?courseId=&keyword=；POST/PUT/DELETE /knowledge-nodes、/knowledge-edges（教师）。
问答：POST /chat/sessions、GET /chat/sessions/{id}、POST /chat/sessions/{id}/messages（可选 SSE）；POST /chat/messages/{id}/feedback。
数据分析：POST/GET /analysis/datasets；GET/DELETE /analysis/datasets/{id}；POST /analysis/datasets/{id}/profile（重试画像）；GET /analysis/datasets/{id}/download；POST /analysis/datasets/{id}/runs；GET /analysis/runs/{id}；GET /analysis/runs/{id}/report（docx）；GET /analysis/methods。数据集可见性 = uploader ∨ admin ∨ 课程可读；删除另需 uploader/admin/课程可管理；越权 404。
AI 内部：POST /internal/ingest、POST /internal/retrieve、POST /internal/generate、GET /internal/health；分析模块 POST /internal/analysis/profile、POST /internal/analysis/run、POST /internal/analysis/report、GET /internal/analysis/methods。分析 run 在 Ollama 可用时追加 AI 解读（只读聚合结果 + 数字回查，失败降级为 null 且统计仍成功）；report 在含解读时插入标注为仅供参考的 AI 段。服务间密钥或 mTLS；不得暴露公网。

浏览器业务 API 使用服务端 HTTP Session 与 HttpOnly 会话 Cookie；登录状态保存在 Spring Security `SecurityContextRepository` 中。所有写请求保留 CSRF 校验，前端先读取 `GET /auth/csrf` 并在 `X-XSRF-TOKEN` 请求头回传。开发环境由 Vite 将 `/api` 代理到 Spring Boot，生产环境由同源反向代理转发，避免开放宽泛 CORS。`POST /auth/refresh` 刷新当前会话有效期；`POST /auth/logout` 由服务端注销会话。

新环境通过 `AUTH_BOOTSTRAP_ADMIN_ENABLED=true`、`AUTH_BOOTSTRAP_ADMIN_USERNAME` 和 `AUTH_BOOTSTRAP_ADMIN_PASSWORD` 一次性创建首个管理员；密码只从环境变量读取并用 Spring Security PasswordEncoder 哈希后入库。引导逻辑仅在用户名不存在时创建账号，不覆盖既有账户。角色以 `roles` / `user_roles` 为准；课程读取要求管理员、课程所有者或课程成员，课程管理要求管理员或有教师权限的课程所有者/成员。禁用账户及角色变更在后续请求中重新从数据库加载。

统一错误结构：`{code,message,traceId,details}`；分页采用 `page,size,sort`，列表返回 `items,total,page,size`。写接口支持参数校验、幂等策略和审计。文件下载使用短时授权 URL 或经授权流式代理。

## 6. RAG 与知识库流程

上传→校验与落盘→创建 ingestion_job→解析 PDF 页、PPT 幻灯片、DOCX 段落→清洗并保留 source_locator→按约 500–800 tokens 切块、100 左右重叠（需实测调优）→BGE 向量化→写入 FAISS/Chroma，记录 document_id、chunk_id、页码/幻灯片→教师发布。失败保留错误码并允许重试。撤回或删除时标记不可检索并清理向量；定期与 MySQL 对账。

问答时 Spring 校验会话归属及可见资源，向 AI 服务提供允许的资源 ID；向量检索限制范围，先召回约 8–12 段，再按相似度/可选重排选取上下文。提示模型仅依据上下文回答、不得编造引用；引用由服务端按 chunk 元数据生成，包含文件名与页/幻灯片。低相关度时拒答或提示补充信息。记录模型标识、耗时、检索 chunk、token 用量和用户反馈；避免保存不必要的敏感提问。

本地模型建议先选 Ollama 可运行的 3B–7B 量化 Qwen 指令模型；具体型号按当时可用性、显存和中文效果验证后锁定。Embedding 单独选 BGE 中文/多语模型。设置并发 1–2、上下文上限、超时和显存监控；模型不可用时提供明确降级提示。

## 7. 数据库设计

所有表使用 InnoDB、utf8mb4；时间统一 UTC 存储；主键 BIGINT。MVP 用下列关系表承载图谱，避免早期引入图数据库。

| 表 | 主要字段与约束 | 索引/说明 |
|---|---|---|
| users | id PK, username UNIQUE, email UNIQUE NULL, password_hash, display_name, status, created_at | status；密码仅存强哈希 |
| roles | id PK, code UNIQUE, name | 固定 student/teacher/admin |
| user_roles | user_id FK, role_id FK, PK(user_id,role_id) | role_id |
| courses | id PK, code UNIQUE, title, description, owner_id FK, status | owner_id,status |
| course_members | course_id FK,user_id FK,member_role, PK(course_id,user_id) | user_id |
| resources | id PK, course_id FK NULL, uploader_id FK, title, resource_type, storage_key UNIQUE, mime_type, size_bytes, visibility, status, checksum, created_at | (course_id,status), uploader_id, checksum；软删除 |
| ingestion_jobs | id PK, resource_id FK, status, attempts, error_code, started_at, finished_at | (status,created_at) |
| resource_chunks | id PK, resource_id FK, chunk_no, text_content, locator_type, locator_value, content_hash | UNIQUE(resource_id,chunk_no), resource_id；向量库保存向量 |
| competitions | id PK, slug UNIQUE, name, organizer, summary, official_url, status | status |
| competition_items | id PK, competition_id FK, item_type, title, resource_id FK NULL, year, visibility | (competition_id,year) |
| tools | id PK, slug UNIQUE, name, category, summary, official_url, icon_key, sort_order, is_published | category,sort_order |
| knowledge_nodes | id PK, node_type, name, description, course_id FK NULL, created_by FK, status | (course_id,node_type), name |
| knowledge_edges | id PK, source_node_id FK, target_node_id FK, relation_type, created_by FK, UNIQUE(source_node_id,target_node_id,relation_type) | source_node_id,target_node_id |
| node_resource_links | node_id FK, resource_id FK, PK(node_id,resource_id) | resource_id |
| chat_sessions | id PK, user_id FK, title, created_at | (user_id,created_at) |
| chat_messages | id PK, session_id FK, role, content, model_name, latency_ms, created_at | (session_id,created_at) |
| message_citations | message_id FK, chunk_id FK, ordinal, PK(message_id,chunk_id) | chunk_id |
| message_feedback | message_id FK, user_id FK, rating, comment, UNIQUE(message_id,user_id) | user_id |
| analysis_datasets | id PK, course_id FK NULL, uploader_id FK, title, original_filename, storage_key UNIQUE, mime_type, size_bytes, sha256, row_count, column_count, columns_json, status, error_code, error_message, created_at, updated_at | (uploader_id,created_at), (course_id,created_at)；个人数据集 course_id NULL |
| analysis_runs | id PK, dataset_id FK, requested_by FK, analysis_type, plan_json, status, result_json, interpretation, model_name, warnings_json, error_code, error_message, duration_ms, created_at, finished_at | (dataset_id,created_at), (requested_by,created_at)；结果 AST 只存聚合值 |
| audit_logs | id PK, actor_id FK NULL, action, target_type, target_id, trace_id, created_at | (target_type,target_id), created_at |

外键删除策略默认 RESTRICT；用户停用不级联删除历史。资源撤回使用 status 更新并触发向量不可检索。敏感字段不进入日志。所有教师写入接口校验课程 owner/member 权限。数据库迁移使用 Flyway；生产环境禁用自动建表。

## 8. UI 页面规划

全局：顶部品牌、主导航（课程/竞赛/工具/知识图谱/AI 助手）、登录入口；登录后侧栏依角色变化。统一搜索、加载/空/错误/权限状态；键盘可操作，颜色对比满足基本可读性。

| 页面 | 布局与交互 |
|---|---|
| 门户首页 | 动态渐变 Hero 与 AI 搜索；横向滚动工具卡片（键盘和触屏均可）；精选课程、竞赛、最新资源；动效尊重 prefers-reduced-motion |
| 登录 | 用户名密码、校验错误、密码可见切换；失败限速提示 |
| 学生课程列表/详情 | 搜索筛选、课程卡；详情含介绍、资源分类、学习入口；资源按可见性显示 |
| 竞赛中心/详情 | 按年份/类别筛选；规则、时间、赛题和论文条目；链接标注外部站点 |
| 工具目录/详情 | 横向分类与搜索；功能、适用场景、官方站点/下载链接、相关课程资源 |
| AI 助手 | 对话区、输入框、建议问题；引用 chip 展示文件+页码并可打开资源；反馈与清空会话 |
| 知识图谱 | 课程/实体过滤、搜索；Cytoscape 可缩放拖拽；选节点侧栏显示关系与关联资源；表格备选视图 |
| 教师工作台 | 课程概览、资源解析状态、最近问答反馈；仅显示有权课程 |
| 资源管理 | 上传拖放、元数据、范围、状态过滤；发布/撤回二次确认；解析错误可重试 |
| 知识管理 | 节点/关系表单、重复检查、关联资源；避免首版自由画布编辑 |
| 数据分析 | 上传 CSV/XLSX、变量画像、方法/目的选择、结果三线表、AI 解读、导出 Word；个人与课程数据集、失败可重试、历史运行可回看 |
| 管理员 | 用户、角色、课程授权、审计查询；危险操作记录操作者 |

视觉方向：浅色或深色中性色搭配蓝紫强调色；首页突出内容而非持续动画。后台页面保持高密度、清晰可读，与门户视觉一致但采用效率布局。

## 9. 安全、隐私与运维

HTTPS；密码使用 BCrypt/Argon2；JWT 短时访问令牌配合安全刷新策略；CSRF/CORS、XSS、SQL 注入防护；上传限额、文件类型白名单、随机存储名、路径隔离。按课程和资源可见性做服务端授权。AI 提示注入不能改变权限；检索只接受后端授权范围。生产日志脱敏，设定保留期限；教师发布前确认资料授权。每日数据库备份，文件与索引一并备份或可重建；演练恢复。Docker Compose 适合毕设单机部署，公网前置反向代理；MySQL 不暴露公网，AI 服务仅内网访问。健康检查、磁盘/显存/任务失败监控。

## 10. 非功能要求与验收

- 常规业务接口在毕设演示环境 p95 < 1.5 秒（不含模型生成）；页面首屏目标 < 3 秒。
- 资源越权访问、未发布内容进入检索、教师跨课程写入均必须被拒绝。
- PDF/PPTX/DOCX 样例解析成功；引用页/幻灯片定位与源文件核对一致。
- 无相关知识时助手明确说明证据不足；引用必须对应真实检索片段。
- 上传失败、解析失败、模型不可用均显示可理解状态并可恢复。
- 核心流程覆盖单元/集成测试：授权、资源生命周期、索引过滤、引用映射、图谱关系约束；端到端验收按学生/教师/管理员旅程执行。
- 备份恢复后用户、资源元数据可用，向量索引可按资源重建。

## 11. Codex 分阶段执行计划

每阶段单独提交并先阅读仓库约定；要求 Codex 输出改动摘要、运行方式、迁移说明和验证结果。不得一次生成全系统。

1. **产品骨架**：初始化 Vue3/TS/Tailwind 与 Spring Boot/Flyway/Compose；定义 API 错误、配置和健康检查。提示：按本文架构搭建最小可运行骨架，先不实现业务页面。
2. **身份与授权**：用户/角色/课程成员模型、登录、路由与对象级权限；编写授权测试。
  3. **门户与目录**：首页、课程/竞赛/工具只读页面；使用种子数据和真实响应结构。已发布竞赛与工具可公开读取，课程目录仅返回当前账号拥有或加入的课程。
  4. **资源管理**：上传、元数据、状态机、下载授权、教师页面、审计；先不接 AI。当前本地存储仅作为开发方案，发布代表教师确认资源可用；内容解析与索引后续实现。
  5. **AI 服务**：FastAPI 解析器适配、chunk locator、嵌入、FAISS/Chroma 与 Ollama；用小型样本文档验证引用映射。当前选用 pypdf/python-docx/python-pptx 保留页/段/幻灯片 locator，Chroma 持久化向量，Ollama 提供 embedding；AI 服务只接受内部服务密钥，资源授权仍由 Spring 决定。
6. **问答闭环**：Spring 授权后调用 AI，展示引用、会话、反馈、拒答；验证跨课程隔离。资源发布后由 Spring 调内部服务解析/索引；每次检索只传当前用户可访问的已发布资源 ID；回答引用关联到 MySQL `resource_chunks` 和 `message_citations`。
7. **知识图谱**：关系表 CRUD、查询 API、Cytoscape 页面与资源关联。
8. **部署与收尾**：Docker Compose、反向代理、备份恢复、日志脱敏、性能和验收清单。
9. **智能数据分析（Phase 12 批 A）**：V6 两表、Spring `analysis` 模块与授权、AI `analysis` 包（profile/run/report）、前端 `/analysis` 页、三线表 Word 报告；契约见 `docs/analysis/02-技术方案与最小化改动.md` 与 `docs/analysis/06-批A实施计划与进度.md`，最小改动、同步更新实施文档/分页契约/验收清单。

每个 Codex 提示都要限定“只做本阶段、遵循现有接口、不得擅自新增技术栈、先检查仓库状态、完成后列出文件和验证命令”。阶段依赖顺序不可颠倒；可选项目空间放在核心闭环验收之后。

## 附录 A：实现约定

状态建议：resources `draft,processing,ready,published,withdrawn,failed`；ingestion_jobs `queued,running,succeeded,failed,cancelled`；analysis_datasets `probing,ready,failed`（failed 可重试画像）；analysis_runs `running,succeeded,failed`（同步运行，失败保留 error_code）。资源发布要求解析成功（纯外链资源可跳过）。知识节点类型 `concept,algorithm,tool,competition,course,resource`；关系类型用受控字典（prerequisite, uses, applies_to, teaches, references）。所有时间字段使用 UTC；接口返回 ISO-8601。
