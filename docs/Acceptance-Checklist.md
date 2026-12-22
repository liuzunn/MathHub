# MathHub 验收清单（Phase 8）

适用范围：单机部署（Windows 11 + Docker Desktop/WSL2 + 宿主 Ollama + RTX 4060），对应 [实施文档](MathHub-实施文档.md) 第 10 节。  
验证环境：生产栈 `docker-compose.prod.yml`（Nginx 8081 → Spring Boot → MySQL / FastAPI → Chroma / 宿主 Ollama）。

## 1. 功能与闭环

| # | 验收项 | 结果 | 证据 / 复现方式 |
|---|---|---|---|
| 1.1 | 登录、角色路由、对象级授权 | ✅ | `mvn test` 中 `CourseAuthorizationServiceTest` 5 例；E2E 中学生/教师/管理员路由与 403 行为已实测 |
| 1.2 | 门户、课程/竞赛/工具目录 | ✅ | 只读接口 + 前端页面（Phase 3）；生产栈 `GET /` 200，SPA fallback `/graph` 200 |
| 1.3 | 资源上传/发布/撤回/下载 | ✅ | Phase 6/7 E2E：DOCX 上传 → 发布 `published`；教师 UI 上传→发布状态流转实测 |
| 1.4 | RAG 问答、引用、历史、反馈 | ✅ | 学生 UI 提问返回带 `[资料 3]` 的回答和 5 条段落级引用；`message_citations` 持久化并可回放 |
| 1.5 | 无依据时明确拒答 | ✅ | 空上下文 E2E：`refused=true`，回答“目前没有检索到可用于回答的课程资料…” |
| 1.6 | 知识图谱浏览与维护 | ✅ | Phase 7：`/graph` 5 节点/4 边渲染；`/teacher/knowledge` 节点/关系/资源关联 CRUD 实测 |
| 1.7 | 发布后索引、撤回后不可检索 | ✅ | 发布触发 parse→index；撤回调用 `DELETE /internal/resources/{id}`，检索命中 0 |
| 1.8 | 管理员用户与角色管理 | ✅ | 2026-11-06 复验：`GET /api/v1/admin/users` 200；`/admin` 页面可列账号、创建账号并校验角色（3→4 条），见第 7 节 |

## 2. 安全与越权

| # | 验收项 | 结果 | 证据 |
|---|---|---|---|
| 2.1 | 越权读取课程/图谱 | ✅ | 未选课学生 `GET /graph` → 403；其他课程同样 403 |
| 2.2 | 越权写入节点/关系 | ✅ | 学生 `POST/DELETE /knowledge-nodes` → 403；`GraphAuthorizationServiceTest` 5 例 |
| 2.3 | 未发布/草稿内容不进入检索与图谱 | ✅ | 教师置草稿后学生图谱 5→4 节点；检索只接受已发布资源 ID 过滤 |
| 2.4 | 跨课程关系/资源关联 | ✅ | 跨课程边 → 409；跨课程资源关联在授权层拒绝 |
| 2.5 | CSRF 与内部服务鉴权 | ✅ | 写请求均校验 `X-XSRF-TOKEN`；缺失/错误 `X-MathHub-Internal-Key` → 401 |
| 2.6 | 端口暴露面 | ✅ | 生产栈仅 `web:8081` 发布；MySQL(3306)、AI(8000)、backend(8080) 仅在 Docker 网络内 |
| 2.7 | 响应安全头 | ✅ | `X-Content-Type-Options: nosniff`、`X-Frame-Options: SAMEORIGIN`（同源预览所需，跨站仍禁止嵌入）、`Referrer-Policy: strict-origin-when-cross-origin` |
| 2.8 | 日志脱敏 | ✅ | Nginx access log 只记录 `$request_method $uri`（实测不含查询串）；后端不记录密码/密钥，异常日志仅方法+URI+堆栈 |
| 2.9 | 密钥不入库 | ✅ | `AI_INTERNAL_KEY`、数据库口令只从 `.env`/环境变量读取；`.env` 已 gitignore |

## 3. 性能基线（本地单机，Nginx→后端，n=60）

| 接口 | p50 | p95 | 目标 |
|---|---|---|---|
| 静态 `index.html` | 1.8 ms | 15.7 ms | 首屏 < 3 s ✅ |
| `GET /api/v1/health` | 4.5 ms | 19.9 ms | p95 < 1.5 s ✅ |
| `GET /api/v1/me`（会话） | 4.3 ms | 16.5 ms | ✅ |
| `GET /api/v1/courses` | 4.4 ms | 17.0 ms | ✅ |
| `GET /api/v1/graph?courseId=1` | 5.5 ms | 26.5 ms | ✅ |

> 以上不含 Ollama 生成耗时（受显存与模型加载影响，单次约 3–40 s）。复现见附录 A。

### 3.1 并发基线（2026-11-07，生产栈，本机）

使用 `node scripts/load-test.mjs`，每个接口固定并发、无失败：

| 场景 | 并发 | 请求数 | p50 | p95 | p99 | 吞吐 | 结果 |
|---|---|---|---|---|---|---|---|
| `GET /api/v1/health` | 30 | 600 | 18.1 ms | 28.4 ms | 75.2 ms | 1329.9 req/s | 200×600 |
| `GET /api/v1/competitions`（含 DB） | 30 | 600 | 16.6 ms | 35.1 ms | 75.5 ms | 1375.9 req/s | 200×600 |
| 静态 `/`（Nginx） | 20 | 300 | 6.7 ms | 31.3 ms | 39.4 ms | 1559.2 req/s | 200×300 |

> 未包含 Ollama 生成；AI 问答为单并发（受显存限制），并发指标只覆盖业务与静态接口。

### 3.2 首屏实测（生产栈 8081，Playwright Chromium，3 次取中位数）

| 视口 | TTFB | FCP | LCP | DOMContentLoaded | load | 传输量 |
|---|---|---|---|---|---|---|
| 1440×900 | 315 ms | 432 ms | 432 ms | 343 ms | 402 ms | 88 KB / 4 请求 |
| 768×1024 | 314 ms | 428 ms | 428 ms | 340 ms | 396 ms | 88 KB / 4 请求 |
| 390×844 | 307 ms | 412 ms | 412 ms | 335 ms | 386 ms | 88 KB / 4 请求 |

首屏 LCP 约 0.42 s，低于 3 s 目标；生产构建已拆分路由 chunk，首页只加载入口包。

## 4. 测试覆盖

| 层 | 命令 | 结果 |
|---|---|---|
| 后端单测 | `cd backend; mvn test` | **120 例通过**（B3 后；Phase 10 为 76 例。含 controller 集成测试、安全过滤链、分页校验、搜索与错误映射、LIKE 通配符转义） |
| 前端单测 | `cd frontend; npm run test:unit` | **31 例通过**（渲染、路由守卫、助手会话、分页、搜索页与分页 helper） |
| AI 解析器 | 见附录 A | **3 例通过**（PDF 页码、DOCX 段落、PPTX 幻灯片 locator） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc + vite build` 通过 |
| 生产镜像 | `docker compose -f docker-compose.prod.yml build` | backend / web / ai-service 全部构建成功 |
| 生产栈冒烟 | `docker compose -f docker-compose.prod.yml up -d` | 4 容器 healthy/running；`/api/v1/health` 200 |
| 并发压测 | `node scripts/load-test.mjs ...` | 见 3.1，600 请求 0 失败 |

## 5. 备份与恢复演练

演练步骤：备份 → 写入标记数据（课程 `RESTORE-MARKER-2026`）→ 恢复 → 重启应用 → 校验。

| 检查 | 结果 |
|---|---|
| `scripts/backup.ps1` | ✅ 生成 `backups/<ts>/` 下 `mathhub.sql`、`uploads.tgz`、`chroma.tgz`、`manifest.json` |
| `scripts/restore.ps1 -Force` | ✅ 恢复卷 + 导入 SQL，退出码 0 |
| 恢复后数据 | ✅ 标记课程消失，`PROD-SMOKE-2026` 与 admin 账号仍在；登录 200 |
| 恢复后服务 | ✅ backend healthy，`/api/v1/health` 200 |
| 向量索引恢复 | ✅ `chroma.tgz` 回灌，AI 服务 `/internal/retrieve` 200 |

## 6. 待部署时执行 / 已知边界

| 项 | 状态 | 说明 |
|---|---|---|
| HTTPS | ⏳ 示例就绪，待域名/证书 | 已提供 `docs/examples/nginx-https.conf.example`；公网部署需设置 `SESSION_COOKIE_SECURE=true`、`WEB_BIND=127.0.0.1`、`AUTH_TRUST_FORWARDED_FOR=true`，见 Deployment 9.3 |
| 公网反向代理 | ⏳ 待部署 | 见 `docs/Deployment.md`；MySQL/AI 不暴露公网 |
| 并发压测 | ✅ 本机基线 | 2026-11-07 生产栈 30 并发、600 请求，p95 ≤ 35 ms，0 失败（见 3.1）；真实学生规模仍需按机器与模型显存评估 |
| OCR / 扫描版 PDF | ❌ 不支持 | 实施文档已声明；扫描件需先 OCR |
| 知识图谱自由画布编辑 | ❌ 本期不含 | Phase 7 用表单维护，自由画布留待后续 |
| Neo4j / Redis / 统一认证 | ❌ 本期不含 | 实施文档列为可选第二阶段 |

## 7. 现场复验记录（2026-11-06，本机实测）

| 项目 | 命令 / 操作 | 结果 |
|---|---|---|
| Ollama CLI | `where ollama`、`ollama --version` | `D:\Develop\Ollama\App\ollama.exe`，版本 0.40.14 ✅ |
| 模型 | `ollama list` | `qwen2.5:7b` 4.7 GB、`nomic-embed-text:latest` 274 MB；模型目录 4.62 GB ✅ |
| Ollama 服务 | `GET http://127.0.0.1:11434/api/version` | 200，返回 0.40.14 ✅ |
| AI 全链路 | 学生登录 → 新建会话 → 针对已发布讲义提问 | 200，`refused=false`，答案含 `[资料 4]` 等标注，返回 **4 条引用** ✅ |
| 管理员用户管理 | `GET /api/v1/admin/users` + `/admin` 页面创建账号 | 接口 200；页面账号 3 → 4，角色徽标与状态正确 ✅ |
| 首页课程数据 | 学生登录后访问 `/` | 课程卡显示 `我的课程 · 双端演示课程`；游客回退“课程样例” ✅ |
| 首页赛事数据 | 访问 `/` | 8 张赛事卡来自 `/api/v1/competitions`（含妈妈杯、东三省、APMCM 等）✅ |
| 服务状态 | dev 8080 / 8000 / 5173，prod 8081 | 全部 200 ✅ |

> 本次复验重新启动了开发栈与生产栈，并实际调用了 Ollama 完成 embedding 与生成；与第 3/4/5 节的基线数据相互独立。


## 8. Phase 9 功能补齐与视觉验收（2026-11-06）

### 8.1 功能补齐

| 项目 | 结果 | 证据 |
|---|---|---|
| 课程详情页 | ✅ | 学生 `membership-student` 登录 → `/courses/4` 列出 2 份已发布资料并可下载；教师/管理员额外看到资源管理、知识管理、图谱入口 |
| 课程成员分配 | ✅ | 教师课程详情页选择 `membership-student` 加入 → 成员数 1→2，提示“已添加 … 为学生成员。”；候选列表来自 `GET /api/v1/users?role=student` |
| 资源解析失败与恢复 | ✅ | 停掉 ai-service 后发布 → 500、资源 `failed`、ingestion job `PARSE_FAILED`/attempts=1；页面显示失败徽标与「查看原因」；恢复 ai-service 后点「重试」→ 资源变 `published` |
| 竞赛详情页 | ✅ | `/competitions/mathorcup` 显示 “MathorCup 数学应用挑战赛（妈妈杯）”、主办方、简介、官网 |
| 工具详情页 | ✅ | `/tools/python` 显示 Python 名称、类别、简介与官网入口 |
| 目录页跳转 | ✅ | 课程/竞赛/工具卡片整卡进入对应详情页 |
| 管理员用户管理 | ✅ | `/admin` 列表 + 创建账号（前次已验，本次保留） |
| 回归检查 | ✅ | 后端 `mvn test`：**29 例通过**（新增资源失败/重试 6、成员 5）；前端 `npm run build` 通过 |

### 8.2 视觉与响应式

- 首页 hero：≤960px 改为上下布局，≤760px 导航换行，≤480px 收起插画；标题使用 `text-wrap:balance` 避免孤字。
- 课程/竞赛卡片改用 `ContentMark` 几何标记 + 课程编码缩写，替换 emoji 与符号字形。
- 设计变量扩充到 `tokens.css`（字号、间距、圆角、状态色、阴影、焦点环）。
- 截图留存于 `docs/screenshots/`：`home-before-1440`（改造前）、`home-1440`、`home-768`、`home-390`、`course-detail`、`course-members`、`resource-failed`、`resource-retry`、`resource-retry-error`、`competition-detail`、`tool-detail`、`student-dashboard`、`assistant`、`knowledge-graph`、`admin-users`。

### 8.3 同时修复的既有缺陷

- `GET /api/v1/resources/{id}` 曾因 `ResourceAuthorizationService` 的 EXISTS 子查询少一个右括号返回 500（课程详情/资源详情不可用）；已修复并在本次课程详情与失败重试流程中复验通过。


## 9. 本轮补齐与收尾（2026-11-07）

### 9.1 功能补齐（P0/P1）

| 项目 | 结果 | 证据 / 说明 |
|---|---|---|
| 管理员审计查询 | ✅ | `GET /api/v1/admin/audit?page=&size=&action=&targetType=` 200，返回 `items,total,page,size`；`/admin` 新增「审计日志」页签，支持操作类型、对象类型与分页；页面见 `admin-audit-1440.png` |
| 管理员账号管理 | ✅ | 停用/启用、角色调整、密码重置三个接口；停用与移除自身管理员角色会返回 409；审计写入 `user.created` / `user.status.*` / `user.roles.updated` / `user.password.reset`；实测停用 `audit-temp` 后列表变「已停用」，审计页出现「停用账号」 |
| 竞赛赛题/论文条目 | ✅ | 新增 `V4__competition_items_seed.sql`（10 个赛事共 22 条）与 `GET /api/v1/competitions/{slug}/items?year=&type=`；详情页展示年份与类型筛选，实测 `2024` 过滤 8→3、再选「优秀论文」→1 |
| 登录限速 | ✅ | 同一「用户名+来源」连续 5 次失败后返回 429 + `Retry-After`；第 6 次不再校验密码。实测第 6 次提示“登录尝试过于频繁，请在 247 秒后重试。” |
| 登录密码可见 | ✅ | 密码框右侧「显示/隐藏」按钮，`aria-pressed` 与 `aria-label` 同步；标签改为 `for/id` 关联，避免按钮被读成密码标签 |
| 资源拖拽/筛选/二次确认 | ✅ | 上传区支持拖放并校验扩展名与 50 MB 上限（实测拖入 `拖放测试.pdf` 被接受并显示 640 B）；状态筛选 + 标题搜索（无结果时显示清除筛选空态）；发布/撤回改为自定义确认弹窗，实测撤回弹窗出现、取消后资源仍为「已发布」 |
| 资源在线预览 | ✅ | `GET /api/v1/resources/{id}/preview` 对 PDF/PNG/JPEG/WebP 返回 `inline`、`nosniff`、`SAMEORIGIN`；其它格式 415。课程详情与资源管理页均可打开预览弹窗 |
| AI 建议问题与清空会话 | ✅ | 助手页 4 条建议问题、空状态引导；`DELETE /api/v1/chat/sessions/{id}` 级联清理引用/反馈/消息并校验归属；实测新建→清空后会话数归零并回到欢迎态 |
| 教师反馈概览 | ✅ | `GET /api/v1/teacher/feedback` 按“回答引用了哪些课程资料”归属课程；教师工作台展示有用率、回答数、按课程统计与近期低分反馈。实测 3 条回答、1 条评价、有用率 100% |
| 会话标题 | ✅ | 首问后服务端把「新对话」更新为问题前 40 字；旧会话不回填 |

### 9.2 测试与回归

- `cd backend; mvn test`：**76 例通过，0 失败**。本轮新增 47 例：Admin 12、Course 7、Resource 8、Chat 7、Catalog 4、Audit 2、Auth 2、LoginRateLimiter 3、TeacherFeedback 2。
- 集成测试使用 `@WebMvcTest` + 真实 `SecurityConfig` 过滤链，覆盖：匿名 401 JSON、角色 403、方法级 `@PreAuthorize`、CSRF 缺失 403、Bean Validation 400、`Retry-After` 429、资源预览 415/200 与下载 `attachment`。
- `cd frontend; npm run build`：`vue-tsc` 与 Vite 构建通过。
- 交互回归（Playwright，10/10 通过）：撤回确认与取消、竞赛双筛选、建议问题、新建/清空会话、管理员停用、审计记录、登录限速。

### 9.3 逐页设计审计（390 / 768 / 1440）

对 15 个页面 × 3 档宽度截图，并用脚本检测文档级横向溢出与越界元素；首页工具跑马灯属于刻意横向滚动，不计为缺陷。修复项：

| 问题 | 修复 |
|---|---|
| ≤960px 时 Hero 左右内边距被覆盖为 0，文字贴边似被裁切 | 960/760/480 三档分别恢复 30/22/18px 内边距 |
| ≤600px 主导航被 `display:none` 隐藏，移动端无法进入课程/竞赛/工具 | 改为单行横向滚动导航，保留键盘可达 |
| 工具分类按钮在窄屏被压成两行、单字换行 | `flex-wrap:nowrap` + 横向滚动 + `white-space:nowrap` |
| 管理员页 390px 出现 560px 横向溢出 | 网格列改 `minmax(0,1fr)`，表格在小屏转为卡片式行，操作按钮完整可见 |
| 资源元信息直接展示长 MIME 串并换行 | 改为 PDF / Word / PowerPoint 友好标签，原始 MIME 放入 `title` |
| 登录页「显示密码」按钮嵌在 `label` 内，读屏名称冲突且自动化无法定位 | 拆分为 `label[for]` + 独立按钮 |
| 预览 iframe 被 `X-Frame-Options: DENY` 阻止 | 后端与 Nginx 改为 `SAMEORIGIN`，仅允许同源嵌入 |
| 回答中的 Markdown/LaTeX 原样显示 | 提示词约束 + **前端渲染**：新增 `utils/answerRenderer.ts`，用 markdown-it 解析标题/列表/粗体，用 KaTeX 渲染 `\(…\)`、`\[…\]`、`$…$`、`$$…$$`；回答区改为 `v-html` 渲染并禁用原始 HTML（防 XSS）。2026-11-07 复核确认仅靠提示词仍会出现 LaTeX 定界符，故补此前端渲染 |

截图归档于 `docs/screenshots/`：`home-1440/768/390`、`login-1440`、`competitions-1440`、`competition-detail-1440`、`competition-filters-1440`、`course-detail-1440`、`resource-manager-1440`、`resource-preview-1280`、`resource-confirm-1440`、`assistant-conversation-1440`、`assistant-390`、`teacher-feedback-1440`、`admin-users-1440/390`、`admin-audit-1440`、`knowledge-graph-1440`、`student-dashboard-1440`。

### 9.3.1 复核修正（2026-11-07）

- **Markdown/LaTeX**：本轮独立复核发现“仅调整生成提示词”并不能保证模型不输出 LaTeX（实测回答仍出现 `\[…\]`），浏览器截图亦可见原样文本；已补齐前端渲染（markdown-it + KaTeX，禁用原始 HTML），并用 Playwright 直接调用渲染模块验证：KaTeX 节点生成、粗体/有序列表生效、无残留定界符、`<img onerror>` 被转义。截图见 `docs/screenshots/assistant-render-1440.png`。
- 该修复同时把 AI 助手路由改为懒加载，避免 KaTeX 进入首屏包（主包 193 KB，助手 chunk 372 KB）。


### 9.4 部署收尾

| 项目 | 结果 |
|---|---|
| HTTPS 示例 | 新增 `docs/examples/nginx-https.conf.example`：80→443、HSTS、登录限流、`X-Forwarded-For` 覆盖、`WEB_BIND=127.0.0.1` 说明；未用真实域名/证书实机验证 |
| 每日备份计划任务 | 已注册 `MathHub Daily Backup`（当前用户、每天 02:30、保留 14 天），手动触发 4 次均 `LastTaskResult=0`；`D:\MathHubBackups\backup.log` 记录开始/成功/清理完成 |
| 备份清理 | `scripts/prune-backups.ps1` 默认预演，仅匹配 `yyyyMMdd-HHmmss` 目录，`-Apply` 才删除 |
| 日志轮转 | 4 个生产容器统一 `json-file`，`max-size=20m`、`max-file=5`；Nginx access/error 改输出到 stdout/stderr，`docker logs` 可见且仍只记录 `$uri`（无查询串） |
| 并发实测 | 30 并发、600 请求：health p95 28.4 ms、competitions p95 35.1 ms，0 失败；静态资源 20 并发 p95 31.3 ms |
| 首屏实测 | 1440/768/390 三档 LCP 432/428/412 ms，load ≤ 402 ms，88 KB/4 请求 |

### 9.5 现场复验命令与结果（2026-11-07）

| 检查 | 结果 |
|---|---|
| `cd backend; mvn test` | 76 例通过 |
| `cd frontend; npm run build` | 通过 |
| `docker compose -f docker-compose.prod.yml up -d --build` | 4 容器启动，backend/mysql/web healthy |
| `curl -I http://localhost:8081/` | 200，`X-Frame-Options: SAMEORIGIN`、`X-Content-Type-Options: nosniff` |
| `GET /api/v1/competitions/cmcm/items` | 200，8 条（全站 22 条） |
| `GET /api/v1/resources/6/preview` | 200，`Content-Type: application/pdf`、`Content-Disposition: inline`、`SAMEORIGIN` |
| `Start-ScheduledTask "MathHub Daily Backup"` | `LastTaskResult=0`，生成 `mathhub.sql`、`uploads.tgz`、`chroma.tgz`、`manifest.json` |
| 登录限速 | 第 6 次 429，提示含剩余秒数 |
| Playwright 交互脚本 | 10/10 通过 |

### 9.6 Phase 11 P0 复验（2026-11-07）

| 项目 | 结果 | 证据 |
|---|---|---|
| 真实浏览器 PDF 预览 | ✅ | 使用系统 Edge 打开课程 4 的 PDF 预览，iframe 内正常显示 `MathHub Preview Test` 页面内容、页码 1/1、缩放与下载工具栏；截图 `resource-preview-edge-1280.png` |
| PDF 页码引用 | ✅ | 学生提问 `What does the MathHub preview PDF contain?`，回答附带 `线性规划预览验证 · 第 1 页`（resource 6，locator_type=page，value=1） |
| PPTX 幻灯片引用 | ✅ | 上传两页 PPTX 并发布；`resource_chunks` 记录 slide 1/2；提问“灵敏度分析的步骤有哪些？”，回答附带 `灵敏度分析与论文结构讲义 · 第 2 张幻灯片`（resource 8）；截图 `assistant-citations-1440.png` |
| 仓库内 E2E | ✅ | 新增 `frontend/e2e/`（11 条用例）与 `npm run test:e2e`；匹配版 Chromium 1254 安装到 `D:\AppData\Local\ms-playwright`（经 npmmirror 镜像下载），实测 **11 passed / 0 failed / 0 skipped**；无浏览器时自动回退系统 Edge |
| 渲染修复复核 | ✅ | Edge 中历史 LaTeX 回答生成 6 个 KaTeX 节点、8 处粗体、2 个列表，无 `\[`/`\(` 残留；截图 `assistant-render-edge-1440.png` |
| 前端组件测试（Vitest） | ✅ 16 例 | 新增 `vitest` + `@vue/test-utils` + `jsdom`；`tests/answerRenderer.spec.ts` 7 例（Markdown/KaTeX/图片禁用/XSS/链接）、`tests/routerGuard.spec.ts` 6 例、`tests/assistantPage.spec.ts` 3 例；`npm run test:unit` 通过，已接入 CI frontend job |
| CI 工作流 | ✅ 已通过 | `.github/workflows/ci.yml`：后端 `mvn -B test`、前端 `npm ci && npm run test:unit && npm run build`、可选 E2E（`MATHHUB_E2E_URL` 触发）。`73b7da1` 运行 [success](https://github.com/liuzunn/MathHub/actions/runs/42446698089)：Backend success / Frontend unit tests + build success / E2E skipped；更早 `6e47121`、`12a2516` 同样 success |
| Markdown 图片外链硬化 | ✅ | `answerRenderer` 禁用 `image` 规则，`![alt](url)` 不再生成远程 `<img>`；esbuild + Node 断言：无 `<img>`/`src`、KaTeX 正常、XSS 仍被转义 |
| E2E 本地复跑（2026-11-08） | ✅ | 启动开发栈（MySQL/AI/Ollama/后端/Vite）后执行 `npm run test:e2e`：**11 passed / 0 failed / 0 skipped**；含助手 LaTeX 渲染（KaTeX 6 节点）、资源拖放/预览/撤回确认、管理员审计与自我保护、登录限速 |
| CI 首次远程运行 | ⏳ | `.github/workflows/ci.yml` 已推送；仓库为私有，本地无法用 API 读取 Actions 状态，需在 GitHub Actions 页面确认首次运行 |
> 仓库内 E2E 需要三个角色的账号环境变量，缺少时对应用例标记 `SKIP` 而不是误报通过；详见 `frontend/e2e/README.md`。

### 9.7 结论与边界

- 本轮 P0/P1 功能全部关闭，原有 MVP 闭环（登录/授权、资源生命周期、RAG 引用、图谱、备份恢复）回归通过，**验收结论维持通过**。
- 边界：① HTTPS 仅提供配置样例，未用公网域名与证书实跑；② 无头 Chromium 不渲染 PDF 页面内容，但已用系统 Edge 确认真实浏览器可正常预览；③ 登录限速为单实例内存计数，扩容多实例需换共享存储；④ 备份任务注册为当前用户级，只在登录会话中运行，且依赖 Docker Desktop 已启动；⑤ 竞赛条目为目录数据，暂无附件资源；⑥ 审计日志按时间倒序分页，未做全文检索。
- 演示账号（开发库）：`audit-teacher`（教师）、`audit-student`（学生）；`audit-temp` 已停用，用于账号管理验证；验证用临时管理员 `audit-admin` 在 E2E 期间临时启用，复验结束后再次停用，日常管理请使用原有管理员账号。

## 10. Phase 11 B1 分页实施（2026-11-08）

### 10.1 交付范围

| 层 | 变更 |
|---|---|
| 契约 | `docs/Pagination-Contract.md` v0.2（D1–D6 已评审）；本批只实现 `GET /courses` 与 `GET /courses/{id}/resources` |
| 后端 | `PageQuery`（原始参数判定、legacy/page 模式、400 校验）、`PageResponse`（items/total/page/size）、`InvalidPageParameterException`；`ApiExceptionHandler` 增加类型转换与 NumberFormat 的 400 映射 |
| 后端 | `CourseService`、`ResourceService` 增加 count + limit/offset；legacy 路径不执行 count；排序补 `id` 兜底（`title ASC,id ASC`、`created_at DESC,id DESC`） |
| 后端 | `CourseController`、`ResourceController` 使用原始字符串参数，legacy 调用写 DEBUG 日志（含 endpoint） |
| 前端 | `usePagination`（AbortController + 请求序号丢弃过期响应）、`PaginationBar`（共 N 条、页码、上下页、disabled、390 适配） |
| 前端 | `DirectoryPage` 课程目录、`CourseDetailPage` 课程资料接入分页；其余页面继续走 legacy 数组，待 B2 |
| 不变 | DTO、数据库、鉴权规则均未改；无迁移 |

### 10.2 契约实测（dev MySQL，教师账号）

| 请求 | 结果 |
|---|---|
| `GET /api/v1/courses` | 200，数组 `[4]`（legacy） |
| `GET /api/v1/courses?page=0&size=10` | 200，`page=0,size=10,total=1,items=[4]` |
| `GET /api/v1/courses?size=5` | 200，`page=0,size=5,total=1`（D1：size 单独出现即 envelope） |
| `GET /api/v1/courses?page=-1` | 400，`VALIDATION_FAILED`，`details.page` |
| `GET /api/v1/courses?page=` | 400，`details.page`（空串非法） |
| `GET /api/v1/courses/4/resources` | 200，数组 `[8,6,5,4]`（legacy） |
| `GET .../resources?page=0&size=2` | 200，`total=4`，items `[8,6]` |
| `GET .../resources?page=1&size=2` | 200，`total=4`，items `[5,4]` |
| `GET .../resources?page=9&size=2` | 200，`total=4`，`items=[]`（空页） |
| `GET .../resources?size=101` | 400，`details.size` |
| `GET .../resources?page=abc` | 400，`details.page`（不落 500） |
| `GET /api/v1/competitions/cmcm/items?year=abc` | 400，`details.year`（既有参数也纳入 400 映射） |

双页校验：`page=0/1` 的 id 分别为 `[8,6]`、`[5,4]`，无交集，并集 4 = `min(total, 4)`；两页 `total` 均为 4。

### 10.3 EXPLAIN 与索引结论（D6）

对资源列表（教师视角，`course_id=4`，`LIMIT 20 OFFSET 0`）执行 `EXPLAIN`：

| 表 | type | key | rows | Extra |
|---|---|---|---|---|
| `courses c` | const | PRIMARY | 1 | Using filesort |
| `resources r` | ref | `idx_resources_course_status` | 5 | Using where |

结论：`resources` 走 `(course_id,status)` 索引，扫描 5 行；filesort 发生在 1 行课程 + 5 行资源的规模上，不构成异常，**B1 不新增索引、不触发 B1.1**。数据量增长后按契约第 10 节复评。

### 10.4 测试与构建

| 层 | 命令 | 结果 |
|---|---|---|
| 后端 | `cd backend; mvn test` | **99 例通过 / 0 失败**（新增 23：PageQuery 9、Course 8、Resource 4、Catalog 1、Audit 1） |
| 前端单测 | `cd frontend; npm run test:unit` | **24 例通过**（新增 8：usePagination 4、PaginationBar 4） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc` + Vite 通过 |
| E2E | `npm run test:e2e` | **14 passed / 0 failed / 0 skipped**（新增 3 条分页用例） |
| 移动端 | 390px 打开课程目录与课程详情 | 文档级横向溢出 false；分页条显示“共 1 条”/“共 4 条”，上下页禁用状态正确 |

复核补充（2026-11-08，Lead 独立复跑）：`mvn test` **99 例通过**、`npm run test:unit` **24 例通过**、`npm run build` 通过、E2E **14 passed / 0 failed / 0 skipped**；dev API 实测 legacy 数组、envelope、`size` 单独触发、双页无交集、空页 `total` 保留、`page/size/year` 非法均 400；多参数非法时 `details` 同时包含 `page` 与 `size`（见提交 `4c85962`）。

分页截图：`pagination-courses-1440.png`、`pagination-courses-390.png`、`pagination-resources-1440.png`、`pagination-resources-390.png`。

### 10.5 兼容与边界

- legacy 数组保留；`page=0` 或 `size=10` 单独出现均进入 envelope，符合 D1。
- legacy 路径不执行 count，仅记录 DEBUG 日志；B2 依据日志与调用方清单判定 D5 闸门。
- 审计端点在 B2 前仍为静默截断（D2 决议为 B2 改 400）；其余四个列表仍走 legacy，待 B2。
- B1 未改 DTO/数据库/鉴权；CI 契约层覆盖 HTTP 行为，真实 SQL 的 total 与双页稳定性由本地 MySQL 验证，CI 无法自动覆盖。
- C14（分页 + 既有过滤参数）作用于 B2 的 `year/type/action` 端点；B1 的课程/资源端点没有该类过滤参数，因此未新增 C14，待 B2 补齐。
- 多参数非法（如 page=abc&size=101）必须一次列全 details；B1 已补测试与实现，避免只报第一个字段。

### 10.6 提交

- `2852eca feat: add offset pagination to course and resource lists`（后端、前端、测试与 E2E）。
- 契约 v0.2：`13533b8 docs: adopt pagination decisions and migration gates`。
- `4c85962 fix: report all invalid pagination fields`（多参数错误合并；补 2 例测试）。

## 11. Phase 11 B2 分页收尾（2026-11-08）

### 11.1 交付范围

| 端点 | 变更 | 稳定排序 |
|---|---|---|
| `GET /api/v1/chat/sessions` | page/size + envelope，legacy 数组保留 | `created_at DESC, id DESC` |
| `GET /api/v1/admin/users` | page/size + envelope；角色查询限定当前页用户 | `id ASC` |
| `GET /api/v1/competitions/{slug}/items` | page/size + envelope；year/type 与分页同时生效（C14） | `year DESC, item_type ASC, id ASC` |
| `GET /api/v1/admin/audit` | 参数统一为 `PageQuery`；非法值由截断改为 400（D2） | 既有 `created_at DESC, id DESC` |

配套：

- 新增 `PaginationMetrics`（Micrometer Counter `mathhub.pagination.legacy`，tag `endpoint`），Admin 可读 `/actuator/metrics/mathhub.pagination.legacy`；Nginx 增加只读 `/actuator/` 代理，Spring Security 限定 `ROLE_ADMIN`。
- 前端调用方全部改为显式 `page/size`：首页、学生/教师仪表盘、资源管理、知识管理、图谱、助手、管理员、竞赛详情。
- 竞赛详情改为服务端筛选 + 分页（每页 10 条，选项来自一次 size=100 的全量条目请求）。
- 结算型页面（首页/仪表盘/管理员/助手/资源管理/知识管理）使用 `size=100` 的 bounded slice；契约 13.3 允许，后续规模增长再引入 summary 端点或分页 UI。
- DTO、数据库、业务鉴权未改；无迁移。

### 11.2 契约实测

| 请求 | 结果 |
|---|---|
| `GET /chat/sessions` | 200 数组（教师 0 条；学生回归中 2 条） |
| `GET /chat/sessions?page=0&size=1` | 200，`page=0,size=1,total=2`，items≤1 |
| `GET /admin/users` | 200 数组，9 人 |
| `GET /admin/users?page=0&size=3` | 200，`total=9`，本页 3 人，角色字段完整 |
| `GET /competitions/cmcm/items` | 200 数组，8 条 |
| `GET /competitions/cmcm/items?year=2024&type=problem&page=0&size=2` | 200，`total=2`，items 2 条且 year/type 正确 |
| `GET /admin/audit` | 200，`page=0,size=20,total=20` |
| `GET /admin/audit?page=1&size=2` | 200，`page=1,size=2,total=20`，items 2 条 |
| `GET /admin/audit?size=101` | 400，`details.size`（D2 生效） |
| `GET /actuator/metrics/mathhub.pagination.legacy` | 200（admin），COUNT=22，tags 覆盖 5 个列表端点 |

### 11.3 Legacy 计数与 D5 闸门

- 指标初始快照（E2E 结束后）：`COUNT=22`，`endpoint` 标签为
  `GET /api/v1/courses`、`GET /api/v1/courses/{courseId}/resources`、`GET /api/v1/chat/sessions`、`GET /api/v1/admin/users`、`GET /api/v1/competitions/{slug}/items`。
- 仓库内调用方已全部迁移（grep 无裸列表调用）；计数尚未归零，原因是回归脚本会**故意**调用 legacy 分支验证兼容性。
- 因此 **B2 不删除 legacy 分支**：需满足 D5 三项闸门（调用方清零、一个发布周期、计数为 0）。生产发布后观察指标，再单独提交移除分支。

### 11.4 测试与构建

| 层 | 命令 | 结果 |
|---|---|---|
| 后端 | `cd backend; mvn test` | **107 例通过 / 0 失败**（B2 新增 8：Chat 3、Admin 2、Audit 1、Catalog 1、PaginationMetrics 1） |
| 前端单测 | `cd frontend; npm run test:unit` | **26 例通过**（新增分页 helper 2 例） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc` + Vite 通过 |
| E2E | `npm run test:e2e` | **18 passed / 0 failed / 0 skipped**（新增会话、管理员用户、竞赛过滤 total、legacy 指标 4 条） |
| 页面烟测 | 学生 5 页、教师 3 页、管理员 1 页 | 1440px 无横向溢出；首页/仪表盘/资源/知识/图谱数据正常；控制台无应用错误 |
| 竞赛 UI | `/competitions/cmcm` | “共 8 条”，年份筛选后“共 3 条”，每页 10 条；截图 `competition-pagination-1440.png` |

### 11.5 兼容与边界

- 四个端点 legacy 数组均保留；`size` 单独出现即 envelope；审计始终 envelope。
- 管理员用户与助手会话使用 `size=100` 的 bounded slice，未启用分页条；当前数据量小，避免角色计数与侧栏体验退化。
- `/api/v1/users?role=` 是成员候选目录，不在分页契约 1.3 范围内，保持数组。
- 真实 SQL 的 total/排序稳定性仍由本地 MySQL + E2E 覆盖；CI 契约层不连数据库。
- 生产栈已重建并验证（2026-11-08）：`8081` 健康、前端 bundle 与本地一致；`/courses?page=0&size=1` envelope、竞赛条目分页、审计 `size=101` 400、`/actuator/metrics/mathhub.pagination.legacy` 对 admin 200 / 匿名 401 均通过。
- 资源管理/知识管理使用 `size=100` 的 bounded slice；课程资源超过 100 份时教师只能看到前 100 份，后续需在 B3 补分页或 summary 端点。
- 竞赛详情的年份/类型选项来自一次 `size=100` 请求，条目超过 100 时筛选项可能不全；当前数据量（22 条）不受影响。

### 11.7 独立复核（2026-11-08，Lead）

- 本地复跑：`mvn test` **107 例通过 / 0 失败**；`npm run test:unit` **26 例通过**；`npm run build` 通过；E2E **18 passed / 0 failed / 0 skipped**。
- 契约复核：会话 legacy 数组 2 条 / paged `total=2,items=1`；管理员用户 legacy 9 人 / paged `total=9,本页3`；竞赛条目 legacy 8 条 / `year=2024&type=problem&page=0&size=2` → `total=2` 且 year/type 正确；审计默认 `0/20,total=20`，`size=101` → 400 `details.size`。
- 指标复核：`/actuator/metrics/mathhub.pagination.legacy` 对 admin 返回 COUNT，连续两次 legacy 调用后 **30→32**；学生 403、匿名 401；`endpoint` tag 覆盖列表端点。
- 结论：B2 通过；legacy 分支按 D5 保留，等待生产周期内计数归零与调用方清零后再单独移除。


### 11.6 提交

- `a165bf0 feat: paginate remaining lists and expose legacy metrics`（后端、前端、E2E、Nginx）。
- 本验收记录与截图单独提交。

## 12. Phase 11 B3 搜索与内容发现（2026-11-08）

### 12.1 交付范围

| 能力 | 实现 |
|---|---|
| 全局搜索 | `GET /api/v1/search?q=&type=&limit=`；分组返回 `courses/resources/competitions/tools/nodes`；需登录；`limit` 1–20，默认 5；`type` 支持 `course/resource/competition/tool/node`；空白 q 返回空分组 |
| 搜索权限 | 课程按 owner/成员/admin；资源仅 `published` 且课程可读；竞赛/工具仅公开；知识节点仅 `published` 且公开或课程可读 |
| 首页最新资料 | `GET /api/v1/resources/latest?limit=5`；仅当前账号可读课程的已发布资料；首页展示卡片并链接课程 |
| 目录筛选 | 课程支持 `q/status` 服务端过滤；工具按分类、竞赛按关键词客户端过滤；课程目录显示过滤后总数 |
| 资源管理 | 改为 `usePagination`（每页 10）+ 服务端 `q/status` 过滤，分页条显示总数；移除 100 条 bound |
| 知识管理 | `fetchAllPages` 逐页读取课程与资源，不再截断到 100 条 |
| 搜索页面 | 新增 `/search`：搜索框、类型 tab、分组结果、空态/错误态；首页搜索框提交跳转 `/search?q=` |
| 不变 | DTO、数据库、鉴权边界未改；无迁移 |

### 12.2 契约实测

| 请求 | 结果 |
|---|---|
| `GET /search?q=双端` | 200，`courses=1`、`resources=4`，共 5 条 |
| `GET /search?q=线性` | 200，资源 1 条 |
| `GET /search?q=Python&type=tool` | 200，仅 `tools=1`，其它分组为空 |
| `GET /search` 匿名 | 401 `AUTHENTICATION_REQUIRED` |
| `GET /search?limit=21` | 400（`limit` 1–20） |
| `GET /search?q=%` / `q=_` | 200，所有分组为空（通配符按字面量匹配，不返回全量） |
| `GET /search?type=unknown`（空 q） | 400 `REQUEST_FAILED`（类型校验先于空查询） |
| `GET /resources/latest?limit=5` | 200，4 条，字段含 `courseId/courseTitle` |
| `GET /courses?q=双端&page=0&size=10` | `total=1`；改为不存在关键词后 `total=0` |
| `GET /courses/4/resources?q=讲义&status=published` | `total=2` |
| `/search?q=双端` 390/1440 | 2 个分组，无横向溢出；截图 `search-1440.png` / `search-390.png` |
| 首页最新资料 | 4 张卡片与 API 一致；截图 `home-latest-1440.png` |

### 12.3 测试与构建

| 层 | 命令 | 结果 |
|---|---|---|
| 后端 | `cd backend; mvn test` | **120 例通过 / 0 失败**（B3 新增 13：Search 7、Course filter 1、Resource filter 1、LikePatterns 3、Search 空查询类型校验 1） |
| 前端单测 | `cd frontend; npm run test:unit` | **31 例通过**（新增 5：fetchAllPages 1、SearchPage 4） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc` + Vite 通过；入口 199.60 KB，SearchPage 独立 chunk |
| E2E | `npm run test:e2e` | **24 passed / 0 failed / 0 skipped**（新增搜索分组、最新资料、目录筛选、资源分页、通配符字面量、匿名搜索跳登录 6 条） |
| UI | 搜索/首页/资源管理 1440 与 390 | 无横向溢出；搜索分组、最新卡片、资源分页条正常 |

### 12.4 兼容与边界

- 搜索为 `LIKE` 匹配，按标题/名称排序，不含相关度评分、全文索引或分页；每分组最多 `limit` 条（≤20）。
- 目录筛选：课程/资源服务端，工具/竞赛客户端；竞赛详情的 year/type 过滤保持原实现。
- 首页/学生/教师/管理员/助手仍有 `size=100` 的结算型请求；B3 只修复资源管理与知识管理的 100 条 bound。
- `/api/v1/users?role=` 成员候选目录不在契约范围，保持数组。
- 搜索 SQL 的可见性由当前登录人的课程成员关系决定；未新增跨课程越权测试数据，当前演示库单课程验证。
- 生产栈已重建并验证（2026-11-08）：`8081` 健康、bundle 与本地一致；搜索/最新资料/目录过滤正常，匿名 `/search` API 401，`q=%` 不匹配任何公开目录；4 容器 healthy。

### 12.5 独立复核与修正（2026-11-08，Lead）

- **LIKE 通配符缺陷（已修复）**：原实现未转义用户输入，`q=%`、`q=_` 会返回全部可访问课程/资料/竞赛/工具。新增 `LikePatterns` 工具（转义 `\`、`%`、`_`，限制 100 字符），搜索、课程筛选、资源筛选统一使用；现场复测 `q=%`/`q=_` 各分组均为 0。
- **类型校验顺序（已修复）**：空白查询 + 非法 `type` 原先返回 200 空结果，现先校验类型并返回 400。
- **搜索页鉴权（已修复）**：`/search` 路由补 `meta.auth`，匿名访问跳转登录（API 仍返回 401）。
- **最新资料样式（已修复）**：首页 `.latest-*` 类原先没有 CSS，已补卡片布局与 390 适配；截图重新生成。
- **文案与计数**：搜索结果摘要改为“显示 N 条（每组最多 20 条）”；资源管理失败计数标注为“本页”。
- **复核结果**：`mvn test` **120 例通过**、`npm run test:unit` **31 例通过**、`npm run build` 通过、E2E **24 passed / 0 failed / 0 skipped**；生产栈重建后搜索/最新资料/筛选/匿名 401 均通过。


### 12.6 提交

- `f4d3bd5 feat: add global search latest resources and directory filters`（后端搜索/过滤、前端搜索页/首页/目录/分页、测试与 E2E）。
- 本验收记录与截图单独提交。

## 13. Phase 11 B4 账号设置与课程授权（2026-11-09）

### 13.1 交付范围

| 能力 | 实现 |
|---|---|
| 个人资料 | `GET /api/v1/me/profile` 返回用户名、显示名、邮箱、角色、加入时间；`PATCH /api/v1/me/profile` 更新显示名与邮箱 |
| 会话内同步 | 资料保存后重建 SecurityContext 中的 principal 并写回会话，`GET /api/v1/me` 立即返回新显示名，无需重新登录 |
| 邮箱唯一性 | 大小写不敏感查重，冲突返回 409；空字符串归一为 `NULL`（不占用唯一索引） |
| 自助改密 | `POST /api/v1/me/password`：校验当前密码、新密码至少 12 位、不得与当前密码相同；成功写 `user.password.changed` 审计并轮换 session id |
| 失败限速 | 复用 `LoginRateLimiter`，键为 `password|<userId>|<ip>`；5 次失败后第 6 次返回 429 + `Retry-After`，与登录限速互不影响 |
| 管理员课程授权 | `GET /api/v1/admin/courses` 分页列出全部课程（负责人、成员数、状态，支持 `q`/`status`）；`PATCH /{id}/owner` 变更负责人 |
| 成员管理 | 复用既有 `/courses/{id}/members`（`canManageCourse` 已对管理员放开），页面提供列出/添加/移除 |
| 审计 | 新增 `user.profile.updated`、`user.password.changed`、`course.owner.changed`，管理台标签与筛选候选同步 |
| 前端 | `/settings` 账号设置页（资料 + 改密，含显示密码与客户端校验）；`/admin/courses` 课程授权页（分页、筛选、成员面板、负责人交接）；头部新增「账号设置」入口 |

### 13.2 契约实测（dev MySQL）

| 场景 | 结果 |
|---|---|
| `GET /me/profile` | 200，返回 `username/displayName/email/roles/createdAt` |
| `PATCH /me/profile` 正常 | 200；随后 `GET /me` 立即返回新显示名（会话 principal 已刷新） |
| `displayName` 全空白 | 400 `VALIDATION_FAILED`，`details.displayName=不能为空` |
| 邮箱与其他账号重复（大小写不同） | 409「该邮箱已被其他账号使用。」 |
| 邮箱置空 | 200，落库为 `NULL`，不触发唯一约束 |
| 改密：当前密码错误 | 400「当前密码不正确。」 |
| 改密：新密码 11 位 | 400「新密码至少需要 12 个字符。」 |
| 改密：成功 | 204；旧密码随即失效，新密码可登录；session id 轮换（HTTP 客户端需跟随 `Set-Cookie`，浏览器自动完成） |
| 改密限速 | 连续 5 次错误后第 6 次 429，`Retry-After: 298`，响应体 `TOO_MANY_REQUESTS` |
| `GET /admin/courses`（管理员） | 200 数组；分页 `page/size` 与 `q`、`status` 生效 |
| `GET /admin/courses`（教师 / 匿名） | 403 `ACCESS_DENIED` / 401 |
| `PATCH /admin/courses/4/owner` | 200，返回新负责人；重复同一负责人 409；学生账号 400；测试后已还原为原负责人 |

> 说明：改密成功会轮换 session id，用 curl 复现时每个请求都要带 `-c` 接收新 Cookie，否则后续请求会 401；浏览器端透明。

### 13.3 测试与构建

| 层 | 命令 | 结果 |
|---|---|---|
| 后端单测 | `cd backend; mvn test` | **151 例通过 / 0 失败**（B4 新增 31：ProfileService 7、ProfileController 10、AdminCourseService 6、AdminCourseController 8） |
| 前端单测 | `cd frontend; npm run test:unit` | **42 例通过**（新增 AccountSettingsPage 6、AdminCoursesPage 5） |
| 前端构建 | `cd frontend; npm run build` | 通过（入口 200.83 KB；`AccountSettingsPage` 6.88 KB、`AdminCoursesPage` 9.64 KB 独立 chunk） |
| E2E | `cd frontend; npm run test:e2e` | **27 passed / 0 failed / 0 skipped**（新增 `account-profile-update`、`account-password-validation`、`admin-course-authorization`） |

### 13.4 边界

- 会话为 Tomcat 内存会话（无 spring-session），因此改密只能轮换当前会话 id，**不能**踢掉其他设备；多实例部署需先引入共享会话存储。
- 改密限速与登录限速同为单实例内存计数，扩容时需换共享存储。
- 邮箱不发送验证邮件，仅做格式与唯一性校验；展示名、邮箱修改不触发通知。
- 负责人只能是 `teacher` 或 `admin` 且状态为 `active`；接口不允许把负责人设为学生，也不做“负责人必须同时是成员”的自动补成员。
- 课程授权页复用课程成员接口，未新增批量授权/批量导入；成员候选来自 `/api/v1/users?role=`（数组端点，按契约 D4 不纳入分页）。

### 13.5 独立复核与生产验证（2026-11-09，Lead）

Docker Desktop 恢复后完成原计划待办：

- **本地复跑**：`mvn test` **151 例通过 / 0 失败**、`npm run test:unit` **42 例通过**、`npm run build` 通过、E2E **27 passed / 0 failed / 0 skipped**。
- **资料**：PATCH 后 `GET /me` 立即返回新显示名；空白显示名 400；邮箱与他人重复（含大小写变体）409；邮箱置空返回 `null`。
- **改密**：错误当前密码/11 位新密码/与当前相同均 400；成功后 session id 轮换（旧 Cookie 401、新 Cookie 200），旧密码登录 401、新密码 200；连续 5 次错误后第 6 次 429。
- **课程授权**：`/admin/courses` 管理员 200（legacy 数组与 `page/size` envelope 均正常）、教师 403、匿名 401；负责人切换 `dashboard-teacher → audit-teacher → dashboard-teacher` 并还原，重复负责人 409、学生 400；成员添加/移除 200。
- **生产栈**：已重建（`assets/index-CdUtC_9k.js` 与本地一致），`8081` 的 `/me/profile`、`/admin/courses` 返回 200，匿名 `/admin/courses` 401，4 容器 healthy。
- **截图**：新增 `account-settings-1440/390.png`、`admin-courses-1440/390.png`，已收录到截图索引。

已知边界补充：

- 课程授权页的负责人候选来自 `/users?role=teacher`，界面只显示教师；后端允许管理员担任负责人，但界面暂不可选（`/users` 的 role 过滤仅支持 student/teacher）。
- E2E 的资料/负责人用例会在成功后恢复演示数据；若断言中途失败，可能残留被修改的显示名或负责人，重跑前需人工核对。


### 13.6 提交

- 后端：`ProfileService/ProfileController/ProfileView`、`AdminCourseService/AdminCourseController`、`ActionRateLimitedException` 与异常映射。
- 前端：`AccountSettingsPage.vue`、`AdminCoursesPage.vue`、路由与头部入口、审计标签。
- 测试：`ProfileServiceTest`、`ProfileControllerTest`、`AdminCourseServiceTest`、`AdminCourseControllerTest`、两个 Vitest 页面测试、3 条 E2E。

## 附录 A：复现命令

```powershell
# 后端测试
cd backend; mvn test

# 前端类型检查与构建
cd frontend; npm run build

# 生产栈
curl http://localhost:8081/api/v1/health
curl -I http://localhost:8081/

# 备份 / 恢复
.\scripts\backup.ps1
.\scripts\restore.ps1 -BackupPath .\backups\<时间戳> -Force
docker compose -f docker-compose.prod.yml restart backend ai-service

# AI 解析器测试（用已构建镜像）
docker run --rm -v "${PWD}\ai-service\tests:/service/tests:ro" mathhub-prod-ai-service python -m unittest discover -s tests
```


## 14. 毕设范围简化与最终状态（2026-11-09）

- 决定：**不执行 B5 公网 HTTPS/证书/Redis/Prometheus/部署窗口**；生产保持单机 HTTP 8081 作为部署冒烟，业务演示使用开发栈（5173 + 8080）。
- 保留：Docker Compose + Nginx 反代、备份计划任务与恢复演练、日志轮转、健康检查、全部自动化测试。
- 明确不做：域名/证书/HTTPS 公网入口、Redis 共享会话与限速、Prometheus/Grafana、多实例、停机窗口。
- 最终验证（2026-11-09）：后端 151 例、前端 42 例、E2E 27 条通过；生产 8081 健康。
- 将来若公网部署，按 [Deployment-Window-B5.md](Deployment-Window-B5.md) 恢复执行，不影响当前答辩。

## 15. Phase 12 批 A 智能数据分析（2026-12-01）

范围：V6 两表、Spring `analysis` 模块（上传/画像/运行/报告/授权/审计）、ai-service `analysis` 包（profile/run/report）、前端 `/analysis` 页、CI `ai-tests`；不包含异步、图表、EFA/中介/多重比较（P1）。

| # | 验收项 | 结果 | 证据/复现方式 |
|---|---|---|---|
| 15.1 | 后端编译与测试（既有 151 例 + 新增 analysis 测试） | ✅ **210 tests, 0 failures**（151 既有 + 59 新增） | `cd backend; mvn -B test`（2026-12-01 本机实测，exit 0） |
| 15.2 | 前端单测与构建（既有 42 例 + 新增 AnalysisPage） | ✅ **51 tests 全绿**，`vue-tsc + vite build` 成功（AnalysisPage chunk 19.92 kB） | `cd frontend; npm run test:unit; npm run build`（2026-12-01 本机实测，exit 0） |
| 15.3 | AI 服务测试（parser 既有 + analysis 新增） | ✅ **40 tests OK**（含既有 parser 3 例） | `cd ai-service; $env:AI_INTERNAL_KEY="test-key"; python -m unittest discover -s tests -v`（exit 0） |
| 15.4 | parser-only 兼容：只装 requirements-parser.txt 时可 `import app.main`，数值测试 skip | ✅ 临时 venv 实测：`import app.main` OK；40 tests 中 **36 skipped**（parser/惰性导入用例执行）；Lead 复验 import app.main 时 numpy/pandas 均未加载 | CI ai-tests 新增 parser-only venv 步骤；本地 venv 实测 |
| 15.5 | 上传→画像→运行→结果→Word 导出全链路（开发栈） | ✅ **全链路通过**：MySQL 8.0.44（隔离 datadir，3307，Flyway V1–V6 成功）→ Spring 8080 → AI 8000 → Vite 5173；admin 登录 → 上传 176×21 → ready → run 200（47.5 s，succeeded，model=qwen2.5:7b，interpretation 480 字）→ 历史 total=1 → 报告 200（50,485 B，14 表，含 AI 段）；Playwright UI 再次运行 8.2 s（12 表、AI 509 字）并成功导出 docx | 证据：`docs/analysis/acceptance/01-analysis-results.png`、`02-ui-run-results.png`、`03-upload-state.png`、`e2e-report.docx`、`ui-export-report.docx`、`db-evidence.txt` |
| 15.6 | 授权：个人/课程数据集读、删、下载、报告；越权 404 | ✅ 真机：匿名列表 401；缺 CSRF 上传 403；非法文件类型 415；student01 跨账号 GET dataset/run/report/download 与 POST run **全 404**，列表为空；admin 正常；methods 返回 13 项；报告头 `application/vnd...wordprocessingml.document` + RFC 5987 文件名 | 复现脚本/记录见 `docs/analysis/08-验收运行手册.md`；`AnalysisAuthorizationServiceTest` 14 例 |
| 15.7 | 失败与降级：画像失败可重试、AI 不可用/解读失败仍返回统计 | ✅ 单元测试覆盖画像失败/重试、AI 502/422、解读 null 仍 succeeded；AI 服务层真机停 Ollama 已验证 run 200 + interpretation=null + `ollama_unavailable`；全栈「停 AI 服务」路径由后端单测覆盖，未单独制造失败 run | `AnalysisServiceTest`、`ai-service/tests/test_narrative.py` |
| 15.8 | 审计动作 `analysis.dataset.uploaded/deleted`、`analysis.run.created` 可在管理台检索 | ✅ 真机 `GET /api/v1/admin/audit` 返回 5 条：`analysis.dataset.uploaded` ×2、`analysis.run.created` ×2、`user.created` ×1；Playwright 打开管理台成功（审计区加载，截图 `acceptance/04-admin-audit.png`），未逐条点验每个标签 | `docs/analysis/acceptance/db-evidence.txt`；`AdminDashboardPage.vue` |

命令基线：`cd backend; mvn -B test`；`cd frontend; npm run test:unit; npm run build`；`cd ai-service; python -m unittest discover -s tests -v`。

> **已知限制/遗留**：① 本次 E2E 使用本机隔离 MySQL 8.0.44（datadir `C:/path/to/data-mathhub-accept`，端口 3307），不是 `docker-compose.prod.yml`；生产 compose 仍需 Docker Desktop 可用；V6 迁移已实际执行成功；② AI 调用未加单请求 read timeout（Nginx 300s 兜底，批次 C 抽传输层统一处理）；③ 批 A 的 `/run` 解读字段在批 B 已接入（见 §16）；④ 全栈「停 AI 服务」路径未制造失败 run（后端单测覆盖），管理台审计页 UI 未逐页点验。启动/复现见 [08-验收运行手册.md](analysis/08-验收运行手册.md)。

## 16. Phase 12 批 B AI 解读与运行历史（2026-12-01）

范围：AI `/internal/analysis/run` 追加 `interpretation/interpretation_error/model`（Ollama 契约 B 最小版 + 数字回查 + 降级）；后端报告附加已入库解读；前端数据集运行历史/回看。不包含契约 A/C、异步、图表与 P1 方法。

| # | 验收项 | 结果 | 证据/复现方式 |
|---|---|---|---|
| 16.1 | AI 服务测试（既有 40 例 + 新增） | ✅ **53 tests OK**（既有 40 + 新增 13） | `cd ai-service; $env:AI_INTERNAL_KEY="test-key"; python -m unittest discover -s tests -v`（2026-12-01，exit 0） |
| 16.2 | 后端测试（既有 210 例 + 报告附加解读测试） | ✅ **213 tests, 0 failures**（+3） | `cd backend; mvn -B test`（exit 0） |
| 16.3 | 前端测试与构建（既有 51 例 + 历史/回看用例） | ✅ **57 tests 全绿**，build 成功 | `cd frontend; npm run test:unit; npm run build`（exit 0） |
| 16.4 | Ollama 真机 smoke：`/run` 返回非空 interpretation，数字回查通过；Ollama 停止时统计仍 200、interpretation=null | ✅ 真机：run 200、4.6 s、interpretation 303 字、model=qwen2.5:7b、error=null（数字回查通过）；停 Ollama 后：run 200、7 个分析、interpretation=null、error=`ollama_unavailable` | 本机 Ollama + `POST /internal/analysis/run`；首次 cold smoke 30 s 超时后已将超时调为 90 s、`num_predict=420` |
| 16.5 | 报告含解读时出现「AI 解读（仅供参考，需人工核对）」段，无解读时不变 | ✅ 真机 docx：含 AI 段（has_ai_section=True），14 张表、96 段；无/空白解读回归由单测覆盖且表格单元格完全一致 | 生成 docx + python-docx 文本检查；`test_report.py` |
| 16.6 | 前端运行历史/回看可用（列表 envelope、点击回看、运行后刷新） | ✅ **UI Playwright 真机通过**：admin 登录 → `/analysis` → 选数据集（21 变量）→ 历史条目回看（12 表、AI 480 字）→ 导出 docx；再通过 UI 新建运行（8.2 s、12 表、AI 509 字）→ 上传第二个数据集（notice 成功、列表 2 条）；浏览器无 console error | 截图 `docs/analysis/acceptance/01–03*.png`；`ui-export-report.docx`；Vitest 57 例 |

> **复跑（2026-12-12 10:19）**：一键脚本 `docs/analysis/acceptance/run-acceptance.ps1` → **API 27/27 PASS + UI 9/9 PASS**（8.5 s、12 表、AI 312 字、报告 14 表含 AI 段、无 console error），证据 `docs/analysis/acceptance/latest/`。
>
> **已知限制**：① 本次全栈 E2E 使用隔离本机 MySQL（3307）+ 开发栈，非生产 compose；② 数字回查为契约 B 的 L1 存在性校验，无重试/句级裁剪/L3 语义校验；③ 报告 AI 段仅为已入库解读的展示，不改变统计表；④ 首次 Ollama 请求含模型加载，冷启动可能接近 90s 超时，演示前建议预热；⑤ 全栈「停 AI 服务」路径未制造失败 run（单元测试覆盖）。批 B 计划见 [07-批B实施计划与进度.md](analysis/07-批B实施计划与进度.md)。

## 17. Phase 12 Docker 全栈验收与内容更新（2026-12-12）

范围：用 `docker-compose.prod.yml`（项目名 `mathhub-accept`）重建全栈；工具目录加入 SPSS；竞赛栏目补齐 2024–2026；导入 3 份课程资料并验证 AI 助手回答；复跑全部分析验收。

| # | 验收项 | 结果 | 证据 |
|---|---|---|---|
| 17.1 | Docker 全栈构建/启动：web/backend/ai-service/mysql，Flyway V1–V8 | ✅ 4 容器 healthy；前端 8081、API 200；V1–V8 应用成功 | `docs/analysis/09-Docker验收与内容更新.md` |
| 17.2 | 修复 Docker 上传卷权限缺陷（命名卷 root 导致 500） | ✅ 新增 `backend/docker-entrypoint.sh`，chown 后 su-exec 降权；上传/发布恢复 | `backend/Dockerfile`、`backend/docker-entrypoint.sh` |
| 17.3 | SPSS 工具加入目录 | ✅ `GET /api/v1/tools` 含 `spss`；`/tools` UI 可见 | `docker-latest/tools.png`、`catalog-result.json` |
| 17.4 | 竞赛栏目近三年（2024/2025/2026） | ✅ 10 个竞赛均含三年 problem 条目；2026 另有 4 条论文占位 | `catalog-result.json`、`competition.png` |
| 17.5 | 导入课程资料并发布索引 | ✅ 3 个 DOCX/PPTX 上传+发布；课程 id=1；student01 为成员 | `course-import.json` |
| 17.6 | AI 助手基于课程资料回答（带引用） | ✅ 3 个问题均非拒答、各 5 条引用；UI 无 console error | `course-import.json`、`assistant.png` |
| 17.7 | AI 引用可打开：站内预览弹窗 + 引用位置/片段 + 下载入口 | ✅ 点击引用弹窗打开；DOCX/PPTX 明确提示下载；截图 `citation-preview.png` | `docker-latest/feature-ui.json` |
| 17.8 | 首页「最新资料」样式修复 | ✅ 卡片网格布局、格式徽标、两行标题截断、悬浮效果、窄屏适配 | `docker-latest/home-latest.png`、`feature-ui.json` |
| 17.9 | 竞赛详情/课程详情滚动解锁 | ✅ 修复预览弹窗无条件锁 `body` 滚动；滚轮实测 scrollY 增加；截图 `competition-scroll.png` | `docker-latest/feature-ui.json` |
| 17.10 | 课件下载与「预览课程」 | ✅ 下载 DOCX 37,938 B；课程详情「预览课程」打开文本预览（段落 1–13），截图 `course-preview.png` | `docker-latest/feature-ui.json`、`courseware-download.docx` |
| 17.11 | 统一 Docker 验收脚本 | ✅ **81/81 PASS**（catalog 14 + course/AI 11 + analysis API 27 + analysis UI 9 + feature UI 20） | `docker-latest/acceptance-report.txt` |

> 本机验收地址 http://127.0.0.1:8081/login；凭据见 `.workbuddy/acceptance-credentials.local.md`（gitignored）。Docker 镜像构建约 30 分钟（首次拉取 Python 依赖），启动后验收约 2 分钟。

## 18. 工程质量打磨（2026-12-13）

范围：Compose 健康依赖与容器隔离、CI 配置校验、预览弹窗焦点管理、资源文本预览测试、分析页文案澄清。完整记录见 [Quality-Polish-2026-12-13](Quality-Polish-2026-12-13.md)。

| # | 验收项 | 结果 | 证据/命令 |
|---|---|---|---|
| 18.1 | Compose 健康检查与依赖顺序 | ✅ AI/backend/web 均 healthy；backend 等 AI healthy、web 等 backend healthy | `docker compose -f docker-compose.prod.yml -p mathhub-accept ps` |
| 18.2 | 容器名不再硬编码，项目可隔离 | ✅ 当前为 `mathhub-accept-{web,backend,ai-service,mysql}-1` | 同上 |
| 18.3 | Compose 配置校验入 CI | ✅ `docker compose -f docker-compose.prod.yml config -q` exit 0 | `.github/workflows/ci.yml` |
| 18.4 | 资源文本预览接口回归测试 | ✅ 216 后端测试（+3：匿名 401、越权 403、正常 chunks） | `cd backend; mvn -B test` |
| 18.5 | 预览弹窗滚动锁/文本预览/焦点回归测试 | ✅ 59 前端测试（+2），`vue-tsc` + Vite build 成功 | `cd frontend; npm run test:unit; npm run build` |
| 18.6 | 全栈回归 | ✅ 81/81 PASS；4 容器 healthy；AI 53 tests OK | `docker-latest/acceptance-report.txt` |
| 18.7 | 备份脚本适配无固定容器名 | ✅ 按 Compose project+service 标签动态解析；备份生成 sql/tgz/manifest，4 容器 healthy | `scripts/backup.ps1 -Project mathhub-accept` |
