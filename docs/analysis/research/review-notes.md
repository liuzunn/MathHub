# 复核意见：02 技术方案 / 03 项目计划书（v0.1）

| 项 | 内容 |
|---|---|
| 复核对象 | `docs/analysis/02-技术方案与最小化改动.md`（**400 行**，SHA-256 `9DA4ECCB…1CD9F9`）、`docs/analysis/03-项目计划书.md`（**402 行**，SHA-256 `8195A6EF…E01E40A`） |
| 复核基线 | 2026-11-30 22:26 工作区只读版本；仓库基线：V5 为最新迁移、后端 151 例/前端 42 例、CI 仅 backend/frontend/e2e 三个 job、仓库内无任何 analysis 代码 |
| 方法 | 对照真实代码、V1–V5、Security/异常/分页/审计实现与 AGENTS/实施文档/分页契约逐条核对；不修改 02/03，只写本文件 |
| 结论 | 方向与"零拓扑变化"判断成立、可落地；**冻结前必须修 3 个严重项**（授权矩阵、parser-only 测试破坏、实施文档未纳入），其余为契约补充与清单准确性问题 |

## 0. 总体结论

- **可落地**：新端点无需改 `SecurityConfig`（默认 `anyRequest().authenticated()` 在 `SecurityConfig.java:93`、方法安全在 `:29`）；内部 key、上传落盘、分页、错误结构、审计、测试脚手架均有现成先例（`ResourceController.java:38-42,61-81`；`ResourceService.java:40-58,108-163,202`；`ChatControllerTest.java:33-59`）。
- **02 在复核期间已由 Lead 修订**（386→400 行）：新增 `sha256` 列、`PUT /variables`（P1）与运行级 `typeOverrides`、统计契约权威性说明、2 表取舍说明。本文件按 400 行版重新校准；若继续修订请按章节标题定位。
- 统计数量：**严重 3 / 一般 27 / 建议 18（共 48 条）**。严重项见 §3 Must Fix。

## 1. 基线事实（复核依据）

| 事实 | 证据 |
|---|---|
| 最新迁移 V5，新增应为 V6 | `V5__message_feedback_created_at.sql:1-3`；`backend/src/main/resources/db/migration/` |
| 既有表规范：InnoDB、无显式 charset、TIMESTAMP 默认、DATETIME 用于任务起止、FK 默认 RESTRICT | `V1__initial_schema.sql:1-20`（resources `:6`、ingestion_jobs `:7`、chat_messages `:16`）；`实施文档:96,120` |
| 对象级授权模式：SpEL + bean | `ResourceController.java:61-74`；`ResourceAuthorizationService.java:14-21`；`CourseAuthorizationService.java:16-59` |
| CSRF/401/403 结构 | `SecurityConfig.java:84-98`；`ApiExceptionHandler` + `ApiErrorWriter`（`ApiExceptionHandler.java:66-70,97-106`） |
| 错误结构 `{code,message,traceId,details}` | `ApiErrorResponse.java:3`；`ApiExceptionHandler.java:108-111` |
| 分页契约仅覆盖 B1/B2 六端点，且 legacy 计划移除 | `Pagination-Contract.md:19-33,302-326,340` |
| 审计动作命名 `entity.verb`、target_type 单目标 | `V1:19`；`ResourceService.java:202`；`AdminDashboardPage.vue:254-281` |
| AI 服务测试入口：`test_parser.py` 从 `app.main` 导入 | `ai-service/tests/test_parser.py:8`；`ai-service/README.md:26-32` |
| CI 现状：backend/frontend 两个必跑 job，无 services | `.github/workflows/ci.yml:14-55` |
| 统计契约 §8.2/§8.4/§8.5 已提供端点、错误码、表建议，02 已引用 | `stat-method-matrix.md:2063,2097,2117`；`02:159,209,211` |
| 仓库无 analysis 代码可复用 | 全仓 grep `analysis/dataset/statistic` 仅命中 `CompetitionDetailPage.vue:39` 的 dataset 标签 |

## 2. 问题清单

### 2.1 V6 数据模型（任务 1）

**通过项**：`02:105-147` DDL 与 V1–V5 风格基本一致——`ENGINE=InnoDB`；不声明 charset（V1 亦无，DB 默认由 MySQL 8.4 与 `database/MathHub-schema.sql:1` 的 utf8mb4 保证）；`created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP`、`updated_at … ON UPDATE` 与 `V1:1,6` 一致；`finished_at DATETIME NULL` 与 `ingestion_jobs`（`V1:7`）一致；FK 无级联与 `实施文档:120` 的 RESTRICT 约定一致；索引命名 `idx_` 前缀一致；`storage_key VARCHAR(512) UNIQUE` 与 resources 同款（`V1:6`）长度可行；**新增的 `sha256 CHAR(64) NOT NULL`（`02:114,156`）补齐了可复现性字段，与 resources.checksum 设计对齐**；2 表 vs 统计契约 6 表的取舍已在 `02:159` 显式记录。

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| V-01 | 建议 | `sha256` 已入库但 DatasetView 未暴露，前端无法展示/核对输入哈希；报告所需的 input_sha256 仅能从库里取 | `02:114,156,196,276` | DatasetView 增加 `sha256`（只读）；报告生成时直接取库值，不依赖 profile 响应 |
| V-02 | 一般 | profile 失败无诊断字段、无重试：datasets 只有 status；`02:76-81` 上传流程第 4 步失败时数据集停在 probing，无 error_code，也没有 reprofile 端点 | `02:118,153,177`；对照 `ingestion_jobs.error_code`（`V1:7`）与 retry 端点（`ResourceController.java:66-68`） | datasets 加 `error_code/error_message`（或写入 warnings_json），增加 `POST /analysis/datasets/{id}/profile` 重试；上传返回可解释状态而非裸 500 |
| V-03 | 一般 | 新状态字典未定义状态机，也未与实施文档状态词表对齐 | `02:118,133`；`实施文档:173` 现有 resources/ingestion_jobs 词表 | 在 `02 §4` 补状态表：datasets probing→ready/failed（可 retry），runs running→succeeded/failed；注明失败的 HTTP/落库语义 |
| V-04 | 一般 | 删除语义与 FK 冲突：02 说删数据集同时删 runs，但两 FK 均为默认 RESTRICT；且未说明文件删除与 DB 事务的原子性 | `02:143-144,157,170`；`实施文档:120`；上传孤儿清理先例 `ResourceService.java:48-58` | 明确顺序：事务内先删 runs 再删 dataset，提交后 `deleteQuietly` 删文件；失败可重试；补删除失败用例 |
| V-05 | 建议 | 列表查询将是 `uploader=? OR 可读课程` 的 OR 条件，两索引对 OR 只能 index merge，数据量大时可能扫全表 | `02:123-124,168` | 当前规模可接受；建议 02 注明"不优化并记录 EXPLAIN"，或改为个人/课程两条查询合并（对照 `Pagination-Contract.md:385` D6） |
| V-06 | 建议 | 写 `finished_at` 用 `CURRENT_TIMESTAMP` 还是 `UTC_TIMESTAMP()` 未说明；现有 ingestion_jobs 用 `UTC_TIMESTAMP()` | `ResourceService.java:186,192`；`02:142,157` | 02 注明 DATETIME 列统一写 `UTC_TIMESTAMP()`（与既有先例一致） |

### 2.2 接口与鉴权（任务 2）

**可行部分**：新端点位于 `/api/v1/**`，默认登录保护（`SecurityConfig.java:93`）；方法级 `@PreAuthorize` 可用（`:29`）；CSRF 由 Cookie 仓库覆盖（`:84-86`）；401/403 由 `ApiErrorWriter` 统一（`:94-98`），无需改 SecurityConfig（`02:320` 的判断正确）。

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| A-01 | **严重** | 授权矩阵自相矛盾且未定义："可见性"不是可执行规则（GET/PUT/下载/runs 多处引用）；DELETE 规则两处不一致（上传者或管理员 vs 上传者或 admin/课程管理者）；个人数据集 admin 可见性未进入列表规则 | `02:169,170,171,172,174,177,335`；`03:143-144` | 冻结一张矩阵：读/跑/下载 = uploader ∨ admin ∨（course_id 非空 ∧ canReadCourse）；删 = uploader ∨ admin ∨（course_id 非空 ∧ canManageCourse）；跨课程一律 404（照 `ResourceAuthorizationService.java:14-21`） |
| A-02 | 一般 | 变量类型修正已补 `PUT /variables`（P1）与运行级 `typeOverrides`，但仍有歧义：`02:153` 写"修正后覆盖 columns_json"（暗示持久化），`02:177` 写 MVP 不持久化、PUT 属 P1；且未说明 auto 方法推荐是否消费 `typeOverrides` | `02:18,153,177,186,193`；`03:79,115,276` | 统一措辞：MVP 仅运行级覆盖（不落库），P1 才持久化；方法推荐/资格判定必须以 `typeOverrides` 后的类型为准；前端在运行前提供类型修正入口 |
| A-03 | 一般 | 9.1 新文件清单没有对象级授权组件；若在 Service 手写检查，会偏离现有 SpEL bean 模式且易漏 | `02:292-303`；现有模式 `ResourceController.java:61-74`、`ResourceAuthorizationService.java:14-21` | 新增 `AnalysisAuthorizationService`（`@Component("analysisAuthorization")`，`canRead(auth,id)`、`courseId(id)`，+~45 行）并列进 9.1；控制器按 resource 先例写 SpEL |
| A-04 | 一般 | 列表"个人+可读课程"的 SQL/admin 分支未定义；02 说 admin 可见个人数据集，但列表规则没写 admin 全量 | `02:152,168`；可参照 `ChatService.java:104-110`（admin 用 roleCodes 判 `?=1`） | 02 补 SQL 要点：`uploader_id=? OR ?=1(admin) OR (course_id IS NOT NULL AND (owner/member))`，count 与列表同一 WHERE；补 admin 视角测试 |
| A-05 | 一般 | 课程数据集创建权限过宽：只要"课程可读"（含学生成员）即可上传对全课程可见的数据集，与个人/隐私语义冲突 | `02:167`；`03:143` | 课程数据集上传限定 `canManageCourse`（教师/管理员），个人数据集所有登录用户；或明确产品决定并加入 UI 提示与测试 |
| A-06 | 一般 | 错误映射承诺不完整：`ResponseStatusException` 一律 code=`REQUEST_FAILED`；AI 4xx/5xx 的 `RestClientResponseException` 无专门 handler，会落 500 `INTERNAL_ERROR` 并打印栈；02 未定义各失败面的 HTTP 码 | `02:209`；`ApiExceptionHandler.java:66-70,102-106` | 02 补映射表：参数/格式 400、超限 413、格式 415、数据不可解析 422、AI 不可用/超时 502、内部 500；Service 显式 catch `RestClientException` 并落 run.error_code；如需细分 code 需新增异常类型（打破"不改 ApiExceptionHandler"边界，建议本轮接受 REQUEST_FAILED） |
| A-07 | 一般 | 同步 run 含 LLM，事务边界未说明；若沿用 `ChatService.ask` 的 `@Transactional` 包住 AI 调用会长时间占用连接；与 60s 降级、Nginx 300s、AI 180s 三处超时未对齐 | `02:85-90`；`ChatService.java:57,69,86`；`03:287`；`nginx.conf:47`；`main.py:185` | 建议 run 两段式：事务 A insert running → 提交 → AI（事务外）→ 事务 B update；明确超时预算（AI 端点 ≤60s 返回降级、Nginx 兜底）；在 02 写明不照搬 ChatService 的写法及原因 |
| A-08 | 一般 | `/analysis/methods` 的数据源未定：若 Spring 代理 AI `/methods`，`AiInternalClient` 需要第 4 个方法；9.2 只列了 3 个，且 AI 不可用时目录不可用 | `02:176,207,309` | 建议方法目录静态放在 Spring（或按 `stat-method-matrix.md` 生成常量），一次返回并缓存；若走 AI 则补第 4 个 client 方法与降级 |
| A-09 | 建议 | 下载/报告文件名直接来自 title/original_filename，未要求清洗 CRLF 与引号 | `02:171,175`；`ResourceController.java:79`；清洗先例 `AiInternalClient.java:31` | 统一 sanitize（去 `"\r\n`、限长）后再进 `ContentDisposition.filename(name, UTF_8)` |
| A-10 | 建议 | 单飞 429 的实现位置未定（Controller/Service），多实例限制未写 | `02:173,348`；`LoginRateLimiter.java:10-13` 已有单实例注释 | 说明放 Service 内存单飞、复用 `ActionRateLimitedException`（`ApiExceptionHandler.java:82-90`），并注明单实例限制 |

### 2.3 9.2 既有文件改动清单（任务 3）

#### 2.3.1 逐项核对

| # | 02 清单（行号） | 03 清单（行号） | 核对结果 | 建议修正 |
|---|---|---|---|---|
| 1 | `AiInternalClient.java +40`（`02:309`） | `+35`（`03:167`） | **低估且两文不一致**：3 个新方法 + 共用手写 multipart 辅助（现有 parse 单方法已 17 行，`AiInternalClient.java:29-45`），实估 +50~60 | 统一为 +55，两文同步；说明是否抽私有 helper |
| 2 | `application.yml +3`（`02:310`） | `+3`（`03:168`） | 略低：YAML 需要一个 `analysis:` 父键 + 3 子键，通常 +4 行 | +4 |
| 3 | `main.py ±6`（`02:311`） | `±6`（`03:169`） | 数量合理（删 4 行依赖 + 2 import + 1 include_router），但见 X-01/X-02 的前置约束 | 保留，补"新建 internal_auth 模块"文件名 |
| 4 | `requirements.txt +4`（`02:312`） | `+4`（`03:170`） | 数量合理（pandas/numpy/scipy/openpyxl），但**遗漏 requirements-parser.txt**（X-01） | +3~4，并把 parser 依赖文件列进清单 |
| 5 | `THIRD_PARTY_NOTICES.md +3`（`02:313`） | `+3`（`03:171`） | 格式核对通过（一行一条，`THIRD_PARTY_NOTICES.md:1-9`）；4 个包建议 +4，补 pandas | +4 |
| 6 | `router.ts +1`（`02:314`） | `+1`（`03:172`） | 正确（动态 import 先例 `router.ts:17-19`） | 保留 |
| 7 | `AppHeader.vue +1`（`02:315`） | `+1`（`03:173`） | 正确（导航 `AppHeader.vue:56-66`；guest 可见链接由 `guard.ts:9-27` 兜底，与 `/graph` 先例一致） | 保留 |
| 8 | `AdminDashboardPage.vue +8`（`02:316`） | `+8`（`03:174`） | 略低：3 个 action 标签 + 2 个 target 类型 + datalist 2 项 + select 2 项，约 +10 | +10 |
| 9 | `ci.yml +18`（`02:317`） | `+18`（`03:175`） | 基本合理；完整 job 含 setup-python/working-directory/install/run 约 +20 | +20，并写死安装清单（C-01） |
| 10 | `.env.example`/`docker-compose.prod.yml +2`（`02:318`） | `+2`（`03:176`） | 合理（`.env.example:17-22`；`docker-compose.prod.yml:51-66`）；`docker-compose.yml` 无需改 | 保留 |

#### 2.3.2 漏项

| 编号 | 级别 | 漏项 | 证据 | 建议 |
|---|---|---|---|---|
| M-02 | 一般 | `ai-service/requirements-parser.txt` 未列入（**必须**，否则现有 AI 测试命令破坏） | `requirements-parser.txt:1-5`；`README.md:69`；`Acceptance-Checklist.md:546-548` | 与 X-01 一并修，列入 9.2 第 11 项 |
| M-03 | 一般 | `docs/MathHub-实施文档.md` 未列入改动（与 D-01 同源） | `AGENTS.md:4`；`03:374-377` | 列入 9.2 文档项 |
| M-04 | 一般 | `ai-service/README.md` 内部端点表（`:13-24`）需补 `/internal/analysis/*` 与依赖说明；`docs/analysis/README.md` 状态需同步 | `ai-service/README.md:13-24`；`docs/analysis/README.md:3,21,29` | 列入文档项（+~8 行） |
| M-05 | 建议 | `database/MathHub-schema.sql` 是手工全量镜像（`database/MathHub-schema.sql:1-3`），不会自动包含 V6 | 同左；全仓无脚本引用 | 02 明确"该文件不作为事实源、本轮不更新"或加同步说明 |
| M-06 | 建议 | 学生/教师工作台入口未列（仅 AppHeader） | `StudentDashboardPage.vue:116-123`；`TeacherDashboardPage.vue:147-150` | 可选各 +1 行，提升发现性 |

#### 2.3.3 规模与一致性矛盾

| 编号 | 级别 | 问题 | 证据 | 建议 |
|---|---|---|---|---|
| M-01 | 一般 | "10 处/+60 行"与清单求和不符：02 表求和 = 86，03 表求和 = 81；03 自身目标 `≤10 处、≤80 行` 也被 81 突破；两文对同一文件估算不一致（+40 vs +35） | `02:9,305,309-318`；`03:18,61,163,167-176` | 统一为"约 11 处 / +80±10 行"，或明确把文档/配置类改动排除在"生产代码"口径外（03:61 写成"生产代码 ≤10 处"） |
| M-07 | 一般 | 新增文件总量自相矛盾：02 表合计 = 60+110+260+60+380+700+220+480+140 = **2,410 行**，标题却写"约 1,300–1,500 行"；03:178 沿用同一数字 | `02:290-303`；`03:178` | 改为 ~2,400 行（或压减 AI 700 行估算后同步两文） |
| M-08 | 建议 | 工期口径：02 说"批 A 2 周"，03 说"批 A 1.5 周"但 M1 定在 T0+2 周 | `02:9`；`03:20,223` | 统一为"批 A 约 2 周" |

### 2.4 AI 服务新增 analysis 包与抽 require_service_key（任务 4）

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| X-01 | **严重** | `main.py` 若在模块顶层 `include_router(analysis)`，会提前 import numpy/scipy/openpyxl；而 `tests/test_parser.py:8` 直接导入 `app.main`，现有"仅装 requirements-parser.txt 跑测试"的命令将 import 失败。02/03 均未把该依赖文件列入改动 | `ai-service/tests/test_parser.py:8`；`requirements-parser.txt:1-5`；`README.md:69`；`Acceptance-Checklist.md:546-548`；`02:311,351` | 方案 A（推荐）：`requirements-parser.txt` 增 numpy/scipy/openpyxl（+3 行）并同步 README/Acceptance 命令与 CI 安装清单；方案 B：analysis 内数值依赖全部改为函数内惰性 import（scipy 计算时才导入），保持 parser-only 环境可跑。二者必选其一并写进 9.2 |
| X-02 | 一般 | 抽 key 依赖的模块与 import 方向未定；若 analysis 包反向 `from app.main import require_service_key` 会形成 main↔analysis 循环导入（main 需 include_router） | `main.py:21,31-34`；`02:311`；`03:169` | 02 写死：新建 `ai-service/app/internal_auth.py`（放 `require_service_key`，保留 hmac 比较逻辑），main 与 analysis 均单向 import 它；analysis 包禁止 import app.main |
| X-03 | 一般 | router 挂载形态未写：必须 `prefix="/internal/analysis"` 且 router 级 `dependencies=[Depends(require_service_key)]`；否则 `/profile`、`/run`、`/methods` 会暴露在根路径且无 key | `main.py:31-34,130-197`；`02:200-207` | 02 补挂载代码形态，并加"无 key 访问 /internal/analysis/* 返回 401"的测试 |
| X-04 | 一般 | POC 与方案的引擎口径不一致：POC 用 pandas 且**自实现统计**（声明不依赖 scipy/statsmodels），而 02 明确 pandas+scipy.stats；`docs/analysis/README.md:21` 还声称 POC 已有"FastAPI 适配层"，但原型目录无 server 文件 | `prototype/ai-analysis-poc/analysis/data_loader.py:19-20`、`engine.py:9-10,22`、`stat_methods.py:20-21`、`report.py:526`；`docs/analysis/README.md:21,29`；`03:20` | 在 02/03 注明：POC 只验证交互、报告版式与结果形态；生产引擎以 scipy 为准（金标准对拍）；修正 README "已完成"与"FastAPI 适配层"表述（当前任务板上 POC 仍 in_progress） |
| X-05 | 建议 | "AI 服务不保存文件"措辞与 FastAPI `UploadFile` 落实不一致（Starlette 会把大文件 spool 到 /tmp） | `02:65` | 改为"不持久化、不落用户数据卷；容器内临时文件随请求结束/容器生命周期丢弃" |
| X-06 | 建议 | profile 与 run 各传一次同一个文件，20k×60 数据约重复传输；若沿用无状态铁律可接受，但需说明 | `02:76-81,85-90,65` | 02 注明"每次请求带文件"的代价与上限；或 run 直接复用已画像数据（不一致时 profile 优先） |

### 2.5 报告流式下载（任务 5）

**结论：现有 RestClient 下"最短且稳妥"的写法不是真流式，而是"AI 返回 byte[] → Spring 整包返回"。** AI 侧已具备 `build_report_bytes`（`prototype/ai-analysis-poc/analysis/report.py:526`），python-docx 已在依赖内（`ai-service/requirements.txt:5`）。

推荐写法（示意，非既有代码）：

```java
// AiInternalClient：+~12 行
public byte[] analysisReport(Map<String,Object> body) {
  return client.post().uri("/internal/analysis/report")
      .header("X-MathHub-Internal-Key", key)
      .contentType(MediaType.APPLICATION_JSON)
      .accept(MediaType.parseMediaType(DOCX))
      .body(body).retrieve().body(byte[].class);
}
// Controller：头写法照 ResourceController.java:79
return ResponseEntity.ok()
    .contentType(MediaType.parseMediaType(DOCX))
    .header(HttpHeaders.CONTENT_DISPOSITION,
        ContentDisposition.attachment().filename(safeName, StandardCharsets.UTF_8).build().toString())
    .header(HttpHeaders.CACHE_CONTROL, "no-store")
    .body(bytes);
```

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| R-01 | 一般 | 报告路径两处不一致：§3.3 写 run 级 `/analysis/runs/{id}/report`，§5.1 写 dataset 级 `/analysis/datasets/{id}/runs/{runId}/report` | `02:94,175` | 二选一（建议 run 级：鉴权链 run→dataset，路径最短，前端只需 runId） |
| R-02 | 一般 | result/interpretation 的读数据库类型未定：JdbcTemplate 取回 String；若 RunView.result 直接放 String 会被二次 JSON 转义；另 `Map.of` 不接受 null，report 请求的 interpretation 可能为 null（降级时） | `02:198`；`AiInternalClient.java:46-58` 现有 `Map.of` 写法；ObjectMapper bean 现成（`SecurityConfig.java:72`） | 方案一：RunView.result 用 `JsonNode`（Service 里 `objectMapper.readTree(resultJson)`）；方案二：record 组件加 `@JsonRawValue` 保留字符串。report 请求体用 `LinkedHashMap`/`ObjectNode`，允许 null |
| R-03 | 一般 | "流式"表述不准确；实现细节未写（错误映射、大小上限、文件名清洗、Content-Type） | `02:98,175,206`；`ResourceController.java:75-81` 下载先例 | 改为"byte[] 附件下载"；加 5MB 上限（超限 502/413）、`RestClientException` → 502 中文提示、文件名 sanitize（A-09）、`application/vnd.openxmlformats-officedocument.wordprocessingml.document`；不要用 `FileSystemResource`/临时文件（违反 02:98"不落盘"） |
| R-04 | 建议 | 报告摘要再调 LLM，使"报告可离线重建"不成立（Ollama 不可用时报告是否还能导出未定义） | `02:262`（报告摘要）；`02:98`（可随时重建） | 明确：报告默认只用已入库 interpretation/模板摘要，不再调 LLM；如需在线摘要则失败降级模板并标注 |
| R-05 | 建议 | 结果 JSON 256KB 上限只在 AI 侧声明，Spring 落库/发送前无校验 | `02:246` | Spring 收到 AI 响应与发送 report 前各校验一次，超限截断/422 并 warning |

### 2.6 CI 与现有 ci.yml 兼容性（任务 6）

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| C-01 | 一般 | `ai-tests` 只写"最小依赖、不装 chromadb"，缺少可执行细节：需 `actions/setup-python`（3.12）、`defaults.run.working-directory: ai-service`（否则 `app` 不在 import 路径）、安装 `requirements-parser.txt` + numpy/scipy/openpyxl（test_parser 会 import app.main；新 test 会 import app.analysis） | `02:351`；`03:294`；`.github/workflows/ci.yml:14-55` 现状；`test_parser.py:8` | 02 写死 job 骨架与 pip 行；与现有 backend/frontend job 独立，不改 job 名，兼容性成立（新增 job 无冲突） |
| C-02 | 建议 | ci.yml 触发分支仅 `phase-2-identity-auth` 与 `main`；Phase 12 若在独立分支开发，push 不触发 CI | `ci.yml:3-8` | 明确走 PR→main 或把 phase-12 分支加入触发列表 |
| C-03 | 建议 | E2E 是否纳入新用例未定（03:296 标可选，需运行栈与账号） | `ci.yml:57-84`；`03:296` | 02 写明"不阻塞 CI，验收时本地跑"即可 |
| C-04 | 建议 | 现有 README CI 段落仍写旧测试数（76/42），新增 ai-tests 后描述过期 | `README.md:86-88`；`Acceptance-Checklist.md:492` | 文档项更新（与 M-04 一起） |

### 2.7 与 AGENTS / 实施文档 / 分页契约的冲突（任务 7）

| 编号 | 级别 | 问题 | 证据 | 修复建议 |
|---|---|---|---|---|
| D-01 | **严重** | `docs/MathHub-实施文档.md` 是 AGENTS 指定的 source of truth，但 V6 两表、`/api/v1/analysis/**`、`/internal/analysis/**`、数据分析页、新状态词表均不在其中；03:374-377 的变更控制只要求更新《02》，与 AGENTS.md:4/12 冲突 | `AGENTS.md:4,12`；`实施文档:61,66,78,98-118,126-138,173`；`03:374-377` | 9.2 增加实施文档修改项：§4 模块边界、§5 API 边界（新增 analysis 路由与 internal 端点）、§7 表清单（V6）、§8 页面规划、附录 A 状态词表；评审通过后先改文档再写码 |
| D-02 | 一般 | AGENTS.md 阶段声明过期（仍写 B4 完成、下一步 B5），而 03:7 声明 Phase 12 且 B5 已简化；验收清单"最终状态"章节也需更新 | `AGENTS.md:5`；`Acceptance-Checklist.md:551-557`；`03:7` | Phase 12 立项批准时同步更新 AGENTS 阶段、README 当前阶段、验收清单新增 Phase 12 节 |
| D-03 | 一般 | 新列表端点未纳入分页契约：是否 legacy 数组、参数校验、稳定排序、是否记 legacy 计数都没有定义；02:347 却计划测 legacy | `Pagination-Contract.md:19-33,302-326,340,389-395`；`02:168,172,347` | 建议 02 明确"新端点仅 envelope、无 legacy、复用 PageQuery（非法参数 400）、排序 created_at DESC,id DESC"，并在契约新增"Phase 12 新端点"小节或登记例外 |
| D-04 | 一般 | 依赖评审口径不一致：02:250/312 已引入 pandas，但 02 的评审清单只列 numpy/scipy/openpyxl；AGENTS.md:7 要求先证必要性与许可 | `02:250,312,394`；`03:170-171`；`AGENTS.md:7`；`THIRD_PARTY_NOTICES.md:1-9` | 02 统一为 pandas/numpy/scipy/openpyxl 四项并补许可（BSD-3/BSD-3/BSD-3/MIT）、版本锁定与镜像体积评估 |
| D-05 | 一般 | 02 的"未决问题"（个人数据集、XLSX、解读默认开启等）在 03 已按定案表述，冻结前状态不一致 | `02:381-387`；`03:143,78,83,275` | 冻结前把 02 §14 改为"决议记录"并标明由谁批准；03 引用决议编号 |
| D-06 | 一般 | 性能目标与实施文档冲突/未对齐：实施文档要求常规接口 p95<1.5s（不含模型生成），02 的 run 默认含解读（10–30s），未声明 SLO 分档 | `实施文档:148`；`02:85-90,187`；`03:282-289` | 02/验收清单写明：统计引擎部分 p95<2s；含解读的 run 端点属"含模型生成"，另列 10–30s/60s 降级，不算入 1.5s 指标 |
| D-07 | 建议 | 实施文档 §8 页面规划无"数据分析"页；AI 服务模块边界（实施文档:61）需补"分析计算与报告"职责 | `实施文档:61,126-138` | 与 D-01 一并更新 |
| D-08 | 建议 | 数据模型/删除语义与实施文档 §7:120 的"FK 默认 RESTRICT、资源撤回用 status"风格需明确：数据集是本轮唯一物理删除 + 无软删除 | `实施文档:120`；`02:157` | 02 §4 增加"生命周期与删除语义"小节 |
| D-09 | 建议 | 02 的"重构触发条件"在本模块创建时即已满足（前端第三份 fetch/CSRF、analysis 模块 >3 文件），读起来像自相矛盾 | `02:373,375`；`02:299` 7 个文件；`AssistantPage.vue:30-44`、`ResourceManagerPage.vue:136-146` | 改为"批 C 固定收口"，或把触发条件改为"同一能力第三次改动" |

## 3. 修复优先级

### Must Fix（冻结前，阻塞实施）

1. **A-01** 授权矩阵（读/跑/下载/删 + admin + 个人/课程）写成可执行表，并给 404 语义。
2. **X-01** parser-only 测试环境：requirements-parser.txt 或惰性 import 二选一，并列入 9.2。
3. **D-01** 实施文档纳入本阶段改动清单（AGENTS.md:4/12）。

### Should Fix（实施前）

V-02/V-03/V-04、M-01/M-02/M-03/M-07、A-02/A-03/A-04/A-05/A-06/A-07/A-08、C-01、X-02/X-03/X-04、R-01/R-02/R-03、D-02/D-03/D-04/D-05/D-06。

### Nice（可随文档修订）

V-01/V-05/V-06、A-09/A-10、M-05/M-06/M-08、X-05/X-06、R-04/R-05、C-02/C-03/C-04、D-07/D-08/D-09。

## 4. 通过项（已核对一致，建议保留）

| 项 | 证据 |
|---|---|
| 服务拓扑零变化成立：无新容器/卷/端口/模型；数据集复用 uploads 卷与备份 | `application.yml:38-40`；`docker-compose.prod.yml:57-58,67-68`；`backup.ps1:11-13` |
| AI 服务无 uploads 卷 → Spring 必须每次传文件，02 方案与现状一致 | `docker-compose.prod.yml:43-44`；`AiInternalClient.java:29-45` |
| 内部 key 复用与网络边界（loopback/内网）正确 | `main.py:31-34`；`docker-compose.yml:12-13`；`ai-service/README.md:11,22` |
| 不改 SecurityConfig/CSRF/会话即可获得登录保护与 401/403 结构 | `SecurityConfig.java:29,84-98`；`ResourceControllerTest.java:230-238` |
| 审计动作命名与单 target_id 模型兼容 | `V1:19`；`ResourceService.java:202`；`AdminDashboardPage.vue:254-281` |
| 分页工具可直接复用（PageQuery/PageResponse/前端 helpers） | `PageQuery.java:11-50`；`PageResponse.java:5-19`；`frontend/src/api/pagination.ts:8-35` |
| 无 DB/Ollama 的测试策略成立（@WebMvcTest + Mockito + 纯函数） | `ChatControllerTest.java:33-59`；`ResourceServiceTest.java:33-56`；`test_parser.py:1-46` |
| V6 只增不改、Flyway 纪律与回滚方式成立 | `V5:1-3`；`application.yml:22-23`；`Deployment.md:199`；`02:367` |
| sha256 已入库并与报告可复现性要求对齐 | `02:114,156,276`；`V1:6` resources.checksum 先例 |
| 统计契约权威性已显式声明，冲突处理路径明确 | `02:70`；`stat-method-matrix.md:1588,1950,2049` |
| 2 表 vs 统计契约 6 表的取舍已显式记录（MVP 精简） | `02:159`；`stat-method-matrix.md:2117` |
| 运行请求改用注册表方法 ID、角色映射与 typeOverrides，与统计契约对齐 | `02:182-194`；`stat-method-matrix.md:225,607,708` |
| 参考文档齐全：01/02/03、stat-method-matrix（§1–§8）、架构图均存在 | `docs/analysis/01-竞品逆向分析.md`；`docs/analysis/diagrams/analysis-architecture.png`；`stat-method-matrix.md:14,225,722,1448,2049` |
| "13 个 MVP 方法"在 02/03 已一致 | `02:251`；`03:205` |

## 5. 复核边界与说明

- 本文件只读复核，未修改 02/03 与任何业务代码；02 复核期间由 Lead 从 386 行修订到 400 行，本文件与行号以 400 行版（SHA-256 前 8 位 `9DA4ECCB`）为准；若继续修订请按章节标题定位。
- 「严重」判定标准：会导致现有测试/验收命令破坏、安全边界不可执行、或违背 AGENTS 指定的 source of truth；不包含"实现工作量增加"类问题。
- 统计引擎正确性、竞品合规、论文实验设计不在本次仓库一致性复核范围（由 `stat-method-matrix.md` 与 01 承担）。
- 建议 Lead 按 §3 的 Must Fix 先改 02/03，再交下一轮复核；本轮不评价 03 排期合理性以外的资源假设。