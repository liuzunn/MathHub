# 工程质量打磨记录（2026-12-13）

本轮按「可运维、可回归、可解释、可交接」的标准做一次收敛性打磨，不改变既有业务契约。

## 1. 审计发现与处理

| 发现 | 风险 | 处理 |
|---|---|---|
| Compose 中 AI 服务无健康检查，backend 只等待 `service_started` | AI 未就绪时 backend 启动，聊天/分析偶发 5xx | AI 增加 `/internal/health` healthcheck；backend 改为 `service_healthy`；web 等待 backend healthy |
| 所有服务硬编码 `container_name: mathhub-prod-*` | 无法同机并行多项目，与 `-p` 隔离实践冲突 | 移除固定容器名，由 Compose 项目名生成；当前验收栈为 `mathhub-accept-*-1` |
| AI 服务、web、backend 无容器权限收敛 | 容器内提权面偏大 | 三个服务加 `security_opt: no-new-privileges:true` |
| AI 镜像无 `.dockerignore` | 构建上下文包含测试/缓存，构建慢且易泄本地文件 | 新增 `ai-service/.dockerignore` |
| `AI_INTERNAL_KEY` 留空时无显式提示 | 部署后聊天/分析全 401，排查成本高 | `.env.example` 明确 fail-closed 语义；代码仍保持安全默认 |
| CI 未校验 Compose 语法 | 合并坏配置后才发现 | CI 新增 `docker compose -f docker-compose.prod.yml config -q` job |
| 资源文本预览接口无控制器测试 | 新能力缺回归保护 | 新增 3 个 MockMvc 测试（匿名 401 / 无权限 403 / 正常返回 chunks） |
| 预览弹窗无焦点管理、滚动锁曾泄漏 | 键盘用户无法可靠关闭/返回；页面被锁滚动 | 打开时聚焦关闭按钮，Tab 循环，关闭恢复原焦点；body 锁仅在打开期间存在 |
| 分析页文案「最多 3 个统计方法」与实际 7 个分析段不一致；「完整样本」口径歧义 | 用户误解结果 | 改为「自动选择统计方法并生成结果表格」；标签改为「全变量完整样本」并加 tooltip；等待提示改为 10–60 秒 |
| 文档/备份脚本依赖固定容器名 | 移除 container_name 后备份/恢复会找不到容器 | backup.ps1/restore.ps1 改为按 Compose project+service 标签动态解析容器；Deployment/09 同步更新 |
| 文档中固定容器名、健康状态过期 | 运维照文档执行会失败 | 更新 Deployment/09 记录为项目作用域容器名与 healthy 状态 |

## 2. 新增回归测试

- 后端 `ResourceControllerTest`：`/resources/{id}/text` 的匿名、越权、正常返回；
- 前端 `resourcePreviewDialog.spec.ts`：body 滚动锁只在弹窗打开期间生效、DOCX 文本预览加载、关闭 emit、焦点落在关闭按钮、引用位置/片段展示；
- 既有测试全部通过。

## 3. 本轮验证（实际执行）

| 命令 | 结果 |
|---|---|
| `cd backend; mvn -B test` | **216 tests, 0 failures, 0 errors** |
| `cd frontend; npm run test:unit` | **59 tests, 11 files, all passed** |
| `cd frontend; npm run build` | 成功（vue-tsc + vite） |
| `cd ai-service; python -m unittest discover -s tests` | **53 tests, OK** |
| `docker compose -f docker-compose.prod.yml config -q` | exit 0 |
| 重建 Compose 栈 | 4 容器 healthy：`mathhub-accept-{web,backend,ai-service,mysql}-1` |
| `scripts/backup.ps1 -Project mathhub-accept ...` | 成功生成 `mathhub.sql`、`uploads.tgz`、`chroma.tgz`、manifest；4 容器状态 healthy |
| `docs/analysis/acceptance/run-acceptance.ps1` | **81/81 PASS**（catalog 14 + course/AI 11 + API 27 + UI 9 + feature 20） |

## 4. 仍未做的（有意保留）

- AI 服务镜像仍以 root 运行：本轮先完成健康检查与权限边界，非 root 需要额外的 Chroma 卷初始化脚本，留作下一轮；
- 未引入 ESLint/Checkstyle/Spotless，避免在没有团队约定时引入新依赖和格式化噪声；
- 本轮改动已随 Phase 12 交付统一提交并推送到 GitHub（2026-12-22）；
- 2026 竞赛条目仍为「题目与资料待归档」占位，未伪造赛题；
- 数据库 `database/MathHub-schema.sql` 是历史快照，Flyway `V1–V8` 才是当前事实源。

## 5. 关键文件

- `docker-compose.prod.yml`、`ai-service/.dockerignore`、`.env.example`、`.github/workflows/ci.yml`；
- `frontend/src/components/ResourcePreviewDialog.vue`、`frontend/tests/resourcePreviewDialog.spec.ts`；
- `frontend/src/pages/AnalysisPage.vue`；
- `backend/src/test/java/org/mathhub/resources/ResourceControllerTest.java`；
- `docs/Deployment.md`、`docs/analysis/09-Docker验收与内容更新.md`。
