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
| 2.7 | 响应安全头 | ✅ | `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: strict-origin-when-cross-origin` |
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

## 4. 测试覆盖

| 层 | 命令 | 结果 |
|---|---|---|
| 后端单测 | `cd backend; mvn test` | **29 例通过**（认证 1、课程授权 5、图谱授权 5、图谱服务 7、资源失败/重试 6、课程成员 5） |
| AI 解析器 | 见附录 A | **3 例通过**（PDF 页码、DOCX 段落、PPTX 幻灯片 locator） |
| 前端构建 | `cd frontend; npm run build` | `vue-tsc + vite build` 通过（62 modules） |
| 生产镜像 | `docker compose -f docker-compose.prod.yml build` | backend / web / ai-service 全部构建成功 |
| 生产栈冒烟 | `docker compose -f docker-compose.prod.yml up -d` | 4 容器 healthy/running；`/api/v1/health` 200 |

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
| HTTPS | ⏳ 待部署 | 本地为 HTTP；公网需前置 HTTPS（域名/证书），并设 `SESSION_COOKIE_SECURE=true` |
| 公网反向代理 | ⏳ 待部署 | 见 `docs/Deployment.md`；MySQL/AI 不暴露公网 |
| 并发压测 | ⏳ 待压测 | 本清单为单机串行基线；并发与显存上限需按实际学生数评估 |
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


## 附录 A：复现命令

```powershell
# 后端测试
cd backend; mvn test

# 前端类型检查与构建
cd frontend; npm run build

# 生产栈
docker compose -f docker-compose.prod.yml up -d --build
curl http://localhost:8081/api/v1/health
curl -I http://localhost:8081/

# 备份 / 恢复
.\scripts\backup.ps1
.\scripts\restore.ps1 -BackupPath .\backups\<时间戳> -Force
docker compose -f docker-compose.prod.yml restart backend ai-service

# AI 解析器测试（用已构建镜像）
docker run --rm -v "${PWD}\ai-service\tests:/service/tests:ro" mathhub-prod-ai-service python -m unittest discover -s tests
```