# MathHub B5 部署窗口操作清单

> 版本 v0.3（2026-11-09）· 状态：**已按毕设范围简化，本文件转为可选未来工作，不再执行公网 HTTPS 部署窗口**
> 适用范围：Phase 11 B5「部署硬化」——HTTPS 真实域名/证书、共享限速与会话（Redis，按决策）、监控告警。
> 配套文档：[Deployment.md](Deployment.md)（部署与运维）、[examples/nginx-https.conf.example](examples/nginx-https.conf.example)（TLS 反代样例）、[Acceptance-Checklist.md](Acceptance-Checklist.md)（验收证据）。

---

## 1. 目的与使用方式

本清单把 B5 拆成「窗口前决策 → 窗口前实现 → 窗口内执行 → 窗口后观察」四段，每一步都给出命令、预期结果与回滚动作。执行时按顺序勾选，任一步验证不通过即就地回滚，不继续后续步骤。

三条使用原则：

1. **决策未定稿不进入窗口。** 第 2 节的六个决策项必须书面确认；其中 D3（Redis）会改变代码与编排，不是纯运维动作。
2. **每个变更都可单步回滚。** 窗口内不叠加未验证的变更。
3. **验收以现象为准。** 不看「容器是 running」，只看第 6 节的可观察结果。

---

## 2. 窗口前决策（必须书面确认）

| 编号 | 决策项 | 可选项 | 影响 | 建议 |
|---|---|---|---|---|
| D1 | 域名与解析 | ① 校园网子域（如 `mathhub.school.edu.cn`）② 公网域名 ③ 仅内网 IP + 自签证书 | 决定证书类型、HSTS 是否可开、是否需要备案 | 优先 ①；纯 IP 场景不开 HSTS |
| D2 | 证书来源 | ① Let's Encrypt（certbot 自动续期）② 学校 CA 签发 ③ 商业证书 | 决定续期方式与到期告警 | ① 最省事；② 需把 CA 根证书装入客户端 |
| D3 | 是否引入 Redis | ① 不引入（单实例，保留内存会话与限速）② 引入（共享会话 + 共享限速 + 可多实例） | ② 需要代码变更（B5.1）、新增容器、故障降级设计 | 单实例答辩演示选 ①；有多实例或「踢下线」需求选 ② |
| D4 | 监控范围 | ① 最低：健康探针 + 磁盘/容器/证书告警 ② 进阶：Prometheus + Grafana 面板 | ② 需要新增依赖与 scrape 配置 | ① 满足答辩与日常运维；② 作为加分项 |
| D5 | 窗口时间与停机预期 | 具体日期、可接受停机分钟数、值班人 | 决定是否需要「先加只读副本」等复杂方案 | 选低峰时段，预留 60 分钟（实际约 20 分钟） |
| D6 | 入口拓扑 | ① 宿主机 Nginx 终止 TLS → 127.0.0.1:8081 ② 前置 Caddy ③ 学校统一反代 | 决定 `X-Forwarded-For` 由谁覆盖、证书放哪 | ① 与现有样例一致，最可控 |

**D6 的硬约束**：无论选哪种拓扑，最终到达容器的 `X-Forwarded-For` 必须由代理**覆盖**（`proxy_set_header X-Forwarded-For $remote_addr;`），否则客户端可伪造来源绕过登录限速。启用 `AUTH_TRUST_FORWARDED_FOR=true` 的前提就是这一条成立。

---

## 3. 当前基线（窗口前必须核对）

| 项 | 现状 | 核对命令 |
|---|---|---|
| 入口 | 单机 Docker Compose，`web` 发布 `${WEB_BIND:-0.0.0.0}:${WEB_PORT:-8081}:80`，HTTP | `docker compose -f docker-compose.prod.yml ps` |
| 对外端口 | 仅 8081；MySQL / AI / backend 均在内部网络 | `netstat -ano \| findstr LISTENING` |
| 会话 | Tomcat 内存会话（无 spring-session），重启即失效 | `grep -n "session" backend/src/main/resources/application.yml` |
| 限速 | 进程内 `LoginRateLimiter`（登录 + 改密共用实现，键不同） | `curl -i -X POST .../auth/login`（连续失败） |
| 响应头 | 应用与 Nginx 均 `X-Frame-Options: SAMEORIGIN` | `curl -I http://localhost:8081/` |
| 日志 | `json-file` 20 MB × 5，Nginx access/error 走 stdout | `docker inspect mathhub-prod-web --format '{{json .HostConfig.LogConfig}}'` |
| 备份 | Windows 计划任务「MathHub Daily Backup」，02:30，保留 14 天 | `Get-ScheduledTaskInfo -TaskName "MathHub Daily Backup"` |
| 监控 | 仅 `/actuator/health`（匿名可读），`metrics` 仅管理员 | `curl -s http://localhost:8081/api/v1/health` |

---

## 4. 窗口前实现（按 D3 / D4 结果取舍）

### 4.1 B5.1 共享限速与会话（仅当 D3 选 ②）

代码范围（需单独一轮实现 + 测试，不在窗口内写代码）：

| 变更 | 内容 | 验收 |
|---|---|---|
| 依赖 | `spring-boot-starter-data-redis`、`spring-session-data-redis` | `mvn -q dependency:tree` 可见 |
| 会话 | `spring.session.store-type=redis`；会话键前缀 `mathhub:session` | 重启 backend 后已登录会话仍有效 |
| 限速 | 抽出 `RateLimiter` 接口，内存实现保留为降级；Redis 实现用 `INCR` + `EXPIRE`（或 Lua 保证原子） | 两个 backend 实例共享计数：A 实例失败 3 次 + B 实例失败 2 次 = 第 6 次 429 |
| 降级 | Redis 不可达时回退内存实现并打 `WARN` + 指标 `mathhub.ratelimit.fallback` | 停掉 Redis 后登录仍可用，日志有降级记录 |
| 编排 | 新增 `redis` 服务（`appendonly yes`、健康检查、不发布端口） | `docker compose ps` 中 redis healthy |
| 测试 | `RateLimiter` 双实现单测、Redis 键过期用例；集成用 compose 冒烟 | 后端测试数只增不减 |

**不引入 Redis 时的等价说明**：单实例部署下内存实现功能正确；边界是「重启丢计数、改密无法踢其他设备、无法水平扩容」，已写入验收清单 13.4，需要在答辩材料中如实说明。

### 4.2 B5.2 监控埋点（仅当 D4 选 ②）

| 变更 | 内容 | 验收 |
|---|---|---|
| 依赖 | `micrometer-registry-prometheus` | `/actuator/prometheus` 返回文本指标 |
| 暴露面 | `management.endpoints.web.exposure.include` 增加 `prometheus`；`SecurityConfig` 限制为管理员 + 仅内网 | 匿名 401、学生 403、管理员 200 |
| 采集 | 宿主机 Prometheus 抓 `127.0.0.1:8081/actuator/prometheus`（经 Nginx 或直连容器内网） | Targets 页 `UP` |
| 告警 | 健康检查失败、5xx 比例 > 1%（5 分钟）、磁盘 < 10%、证书剩余 < 14 天 | 手工触发一次告警（如停 backend）验证通知可达 |

### 4.3 最低监控（D4 选 ①，推荐默认）

不新增依赖，用现成能力组合，已实现为 `scripts/health-watch.ps1`（实测见第 12.2 节）：

```powershell
# 每 5–10 分钟由计划任务运行；失败退出码 1，并可选 Webhook 告警
.\scripts\health-watch.ps1 -DiskDrive D -Domain <域名> -WebhookUrl <告警地址> -LogPath D:\MathHubBackups\health-watch.log
```

- 健康：`GET /api/v1/health` 200 且 `status=ok`；
- 磁盘：剩余比例低于阈值（默认 15%）告警；
- 容器：前缀匹配的容器出现 exited / unhealthy 告警；
- 证书：指定 `-Domain` 后检查剩余天数（默认 < 14 天告警）；
- 日志：沿用 json-file 轮转，错误检索用 `docker compose logs --since 24h backend | Select-String ERROR`。

### 4.4 备份与恢复演练（窗口前必做）

| 步骤 | 命令 | 预期 |
|---|---|---|
| 生成备份 | `.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups` | 生成 `sql/manifest.json/chroma/uploads` 四件套，退出码 0 |
| 校验清单 | 打开 `manifest.json` 核对文件大小与哈希 | 与磁盘文件一致 |
| 恢复演练（在另一套 compose 项目名或测试库） | `.\scripts\restore.ps1 -BackupPath ... -Force` | 恢复后 `/api/v1/health` 200、课程数与备份前一致 |

> 恢复演练必须在窗口前完成一次；窗口内不做首次恢复尝试。

> **备份任务前置条件（评审补充）**：Windows 计划任务依赖 Docker Desktop 运行，Docker 未启动时 `LastTaskResult=1`（2026-11-08/09 已出现两次）。窗口前必须：① 开启 Docker Desktop 登录自启；② 手动 `Start-ScheduledTask "MathHub Daily Backup"` 并确认 `LastTaskResult=0`（2026-11-09 16:58 已复验）；③ 给任务增加失败重试（3 次 / 10 分钟）或开机自启检查。

---

## 5. 窗口执行清单

### 5.1 T-1 天（准备，不停服）

- [ ] 确认 D1–D6 决策已书面记录在本文件末尾「决策记录」。
- [ ] 记录当前镜像与提交：`git rev-parse --short HEAD`、`docker compose -f docker-compose.prod.yml images`。
- [ ] 全量备份并异地复制一份：`.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups`，再复制到移动介质或另一块磁盘。
- [ ] 备份 `.env`：`Copy-Item .env .env.bak-<日期>`。
- [ ] 若走 Let's Encrypt：确认 80 端口可从公网访问（HTTP-01 校验需要），DNS 已生效（`nslookup <域名>`）。
- [ ] 通知使用者维护窗口时间与影响（登录态会因 Cookie Secure 变化需要重新登录）。

### 5.2 T-0 步骤（预计 20 分钟）

| # | 操作 | 命令 / 文件 | 预期 | 失败回滚 |
|---|---|---|---|---|
| 1 | 停写入口 | `docker compose -f docker-compose.prod.yml stop web` | web 停止，8081 不可访问 | `start web` |
| 2 | 改 `.env` | `WEB_BIND=127.0.0.1`、`SESSION_COOKIE_SECURE=true`、`AUTH_TRUST_FORWARDED_FOR=true` | 三项生效 | 还原 `.env.bak` |
| 3 | 重建后端与前端 | `docker compose -f docker-compose.prod.yml up -d --build backend web` | 两容器 healthy/running | 用旧镜像 `up -d`（tag 已在 T-1 记录） |
| 4 | 内网直连自检 | `curl -s http://127.0.0.1:8081/api/v1/health` | 200 | 看 `logs backend`，必要时回滚步骤 2/3 |
| 5 | 先申请证书（此时不要安装引用证书的 TLS 配置） | `certbot certonly --standalone -d <域名>`（先停宿主机 Nginx 释放 80；或用仅 80 的临时 vhost + `--webroot`）；学校 CA 则直接放置证书 | 证书文件存在且未过期 | 保留旧配置；清理失败证书后重试 |
| 6 | 安装/更新宿主机 Nginx TLS 配置 | 以 `docs/examples/nginx-https.conf.example` 为模板替换域名与证书路径 | `nginx -t` 通过 | `nginx -t` 失败则删除新配置，保持旧入口 |
| 7 | reload Nginx | `nginx -s reload` | `curl.exe -I http://<域名>` 返回 301 到 https | 回滚第 5/6 步 |
| 8 | 若 D3 选 ②：启动 Redis 并切换会话/限速 | `docker compose -f docker-compose.prod.yml up -d redis` + 重建 backend | redis healthy；登录后重启 backend 仍在线 | 停 redis、`spring.session.store-type` 回退、重建 backend |
| 9 | 全链路冒烟 | 见 5.3 | 全部通过 | 按项回滚 |
| 10 | 恢复观察 | 保持窗口内 15 分钟盯日志 | 无 5xx 突增 | 触发全量回滚 |

> **证书顺序硬约束（评审补充）**：不要把引用 `fullchain.pem` 的 TLS 配置先装上再申请证书；`nginx -t` 会因证书文件不存在而失败，`certbot --nginx` 也无法在无效配置上工作。先 `--standalone`/`--webroot` 拿到证书，再安装 TLS 配置并 reload。
>
> **续期**：`certbot renew` 之后执行 `nginx -s reload`（certbot timer 的 deploy hook），并保留到期 14 天告警。

### 5.3 窗口内冒烟（逐条执行并记录）

> Windows PowerShell 5.1 中 `curl` 是 `Invoke-WebRequest` 的别名，参数语义不同。下表一律用 `curl.exe`，避免 `-I`/`-s` 被解释成别的含义。

```powershell
# 1. 跳转与证书
curl.exe -I http://<域名>                      # 301 → https
curl.exe -I https://<域名>                     # 200；Strict-Transport-Security 存在
openssl s_client -connect <域名>:443 -servername <域名> < NUL | Select-String "Verify return code"

# 2. Cookie 属性（登录后）
#    浏览器 DevTools：MATHHUB_SESSION 应为 Secure; HttpOnly; SameSite=Lax
curl.exe -i -c cookies.txt -X POST https://<域名>/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"<账号>","password":"<密码>"}'

# 3. 业务主链路
#    登录 → 课程 → 资源上传 → 发布 → AI 问答（含引用）→ 在线预览 → 退出

# 4. 限速不可绕过（直连容器端口应被拒）
curl.exe -s -o NUL -w "%{http_code}" http://<公网IP>:8081/api/v1/health   # 期望连接失败
#    伪造 XFF 打登录接口，仍应按真实来源计数
curl.exe -i -X POST https://<域名>/api/v1/auth/login -H "X-Forwarded-For: 1.2.3.4" -H "Content-Type: application/json" -d '{"username":"nobody","password":"wrong"}'

# 5. 生产 E2E（可选，需账号环境变量）
cd frontend; $env:MATHHUB_WEB_URL="https://<域名>"; npm run test:e2e
```

### 5.4 回滚预案

| 触发条件 | 回滚动作 | 预计耗时 |
|---|---|---|
| 第 4 步内网自检失败 | 还原 `.env.bak` → `up -d backend web` | 3 分钟 |
| 证书/跳转异常 | `nginx -s reload` 回旧配置；必要时 `nginx stop` 并恢复 `WEB_BIND=0.0.0.0` 的 HTTP 访问 | 5 分钟 |
| 登录后立刻掉线 | 多为 `SESSION_COOKIE_SECURE=true` 但实际仍走 HTTP；确认入口为 https 后重试，否则回滚该项 | 3 分钟 |
| 数据异常/迁移失败 | `.\scripts\restore.ps1 -BackupPath <T-1 备份> -Force`，再回滚镜像 | 20 分钟 |
| Redis 引入后会话异常 | 停 redis、回退 `spring.session.store-type`、重建 backend（内存会话恢复） | 10 分钟 |

**全量回滚顺序**：停 web → 还原 `.env` → 用 T-1 记录的镜像 `up -d` → 恢复数据（仅在数据受损时）→ 停 Nginx 或恢复 HTTP 入口 → 通知使用者。

---

## 6. 窗口验收表

| # | 验收项 | 判定方式 | 结果 |
|---|---|---|---|
| 1 | HTTP 全量跳转 HTTPS | `curl -I http://<域名>` = 301 | ☐ |
| 2 | 证书链有效、TLS ≥ 1.2 | 浏览器无警告；`openssl` 校验 0 | ☐ |
| 3 | HSTS 生效 | 响应头含 `max-age=31536000` | ☐ |
| 4 | 会话 Cookie 为 Secure/HttpOnly/SameSite=Lax | DevTools → Application → Cookies | ☐ |
| 5 | 登录、改密、上传、发布、AI 问答、预览、下载 | 手工走通并截图 | ☐ |
| 6 | 限速按真实来源计数，XFF 伪造无效 | 5.3 第 4 条 | ☐ |
| 7 | 8081 不对公网暴露 | 公网 IP 直连失败 | ☐ |
| 8 | 备份任务仍可运行 | 手动触发计划任务，`LastTaskResult=0` | ☐ |
| 9 | 日志可查、无持续 5xx | `docker compose logs --since 30m` | ☐ |
| 10 | 监控/告警可达（按 D4） | 手工触发一次通知 | ☐ |
| 11 | D3 选 ② 时：重启 backend 会话不丢、限速跨实例共享 | 重启后仍登录；两实例计数合并 | ☐ |

---

## 7. 风险登记

| 风险 | 可能性 | 影响 | 缓解 |
|---|---|---|---|
| 证书续期失败导致到期中断 | 中 | 高 | certbot timer + 到期 14 天告警；保留手动续期命令 |
| `SESSION_COOKIE_SECURE=true` 误在 HTTP 环境启用 | 中 | 高（无法登录） | 只在确认 HTTPS 可达后设置；回滚清单单列此项 |
| 代理未覆盖 XFF，限速被绕过 | 中 | 中 | 5.3 第 4 条强制验证；`AUTH_TRUST_FORWARDED_FOR` 与覆盖配置同时改 |
| Redis 单点故障导致无法登录 | 低（若启用） | 高 | 降级到内存限速；`restart: unless-stopped` + 健康检查；会话丢失则要求重新登录 |
| 备份与数据库不一致（备份时有人上传） | 中 | 中 | 窗口内停写；日常备份接受秒级不一致并记录 |
| Docker Desktop 未启动导致任务失败 | 中 | 中 | 计划任务已注明依赖；新增开机自启检查项 |
| 学校网络限制 80 端口，HTTP-01 失败 | 中 | 中 | 改用 DNS-01 或学校 CA 证书 |

---

## 8. 窗口后观察

| 时点 | 观察项 | 命令/位置 |
|---|---|---|
| T+1h | 错误率、登录失败与 429 数量、证书生效 | `docker compose logs --since 1h backend`；浏览器证书信息 |
| T+24h | 备份任务结果、磁盘占用、容器重启次数 | `Get-ScheduledTaskInfo`；`docker ps`；`Get-PSDrive` |
| T+7d | 会话稳定性、AI 服务延迟、日志轮转是否生效 | `docker inspect ... LogConfig`；抽样问答 |
| 发布周期结束后 | legacy 分页指标归零 → 启动 D5 移除 | 管理员登录后浏览器访问 `/actuator/metrics/mathhub.pagination.legacy`，或带会话 Cookie 用 curl 读取 |

---

## 9. 决策记录（窗口前填写）

```
D1 域名：            校园网子域（hostname 由项目负责人于 11-10 前提供；不可解析则内部 DNS + 学校 CA）
D2 证书来源/续期：    Let's Encrypt + certbot timer；80 可达用 HTTP-01，否则 DNS-01；两者不可行改用学校 CA（验收标注内网证书）
D3 Redis：            ☑ 不引入（单实例；多实例/踢下线需求触发 B5.1）
D4 监控：             ☑ 最低（探针 + 磁盘 + 容器 + 证书到期），5 分钟一次；Webhook 地址待提供，未提供前只写日志；Prometheus/Grafana 加分项
D5 窗口时间/停机：    2026-11-11（周三）22:00–23:00，预留 60 分钟，实际停机 ≤10 分钟；如需调整须在 11-10 12:00 前确认
D6 入口拓扑：         宿主机 Nginx 终止 TLS → 127.0.0.1:8081；WEB_BIND=127.0.0.1；XFF 用 $remote_addr 覆盖后
                      才启用 AUTH_TRUST_FORWARDED_FOR=true；HSTS 先不带 includeSubDomains
备份位置/校验人：     D:\MathHubBackups；窗口前恢复演练 + 计划任务 LastTaskResult=0
回滚负责人：          项目负责人（Lead）
```

---

## 10. 与其它文档的关系

- 日常部署、备份、日志、HTTPS 建议：见 [Deployment.md](Deployment.md) 第 6、8、9 节。
- 生产入口样例与 XFF 覆盖写法：见 [examples/nginx-https.conf.example](examples/nginx-https.conf.example)。
- 验收证据与已知边界：见 [Acceptance-Checklist.md](Acceptance-Checklist.md) 第 9–13 节。
- 分页 legacy 分支移除闸门（D5）：见 [Pagination-Contract.md](Pagination-Contract.md) 第 13 节。

## 11. 评审结论（2026-11-09）

- **D1–D6 已定稿**，见第 9 节；D3 选“不引入 Redis”，因此本轮不进入 B5.1 代码实现，保持单实例边界（验收清单 13.4）。
- **两处窗口前必须修复的问题**已写入文档：证书申请必须先于 TLS 配置安装（否则 `nginx -t` 失败）；备份计划任务依赖 Docker，需开启自启 + 失败重试并复验 `LastTaskResult=0`。
- **HSTS** 示例改为不带 `includeSubDomains`，避免影响同域其它服务；确认全部子域 HTTPS 后再加。
- 其余步骤（XFF 覆盖、Secure Cookie、回滚顺序、冒烟、验收表、观察期）评审通过。
- 窗口前仍需完成：恢复演练一次、最低监控脚本（探针/磁盘/容器/证书）、Docker 自启与备份任务复验、域名/证书验证方式确认。

## 12. 窗口前准备记录（2026-11-09）

### 12.1 恢复演练（已完成）

在**隔离环境**执行，未触碰生产容器与卷：临时 MySQL 容器 `mathhub-restore-test-mysql` + 独立卷 `mathhub-restore-test_uploads` / `_ai-data`，演练后已全部删除。

| 数据集 | 来源 | 恢复后行数（users/courses/members/resources/chunks/sessions/audit/competition_items） | 结论 |
|---|---|---|---|
| 生产备份 | `D://MathHubBackups//20261109-165818`（`restore.ps1 -Project mathhub-restore-test -Force`） | 1 / 1 / 0 / 0 / 0 / 0 / 0 / 22，flyway 5 | 与生产基线逐项一致；卷恢复成功（uploads 为空属预期，chroma 192 KB） |
| 开发数据（补充） | 开发库 `mysqldump --single-transaction`（42 KB，17 条 INSERT） | 11 / 1 / 4 / 5 / 9 / 3 / 43 / 22 | 含资源分块与会话的较大数据集导入成功，外键与唯一约束未报错 |

演练同时确认：`restore.ps1` 的 `-Project` 参数能正确指向隔离项目；manifest 字节校验通过；生产库在演练前后行数不变（1 / 0 / 22）。

> **决议（方案 A′：受控播种，不做整库导入）**：生产库为空，完整业务验收需要数据；但开发库含 11 个账号（含停用/测试账号、已知演示密码）和本地审计噪声，整库导入会替换生产管理员并带入测试凭据。因此窗口前用生产管理员通过 API 播种：备份 → 创建干净的 demo-teacher/demo-student → 创建课程并上传开发库同名样本资源、发布 → 加入学生 → 提问生成会话/引用 → 再备份。演示密码放密码管理器，不提交仓库；若必须整库导入，需先备份、隔离恢复演练、导入后立即轮换全部演示账号。

### 12.2 最低监控探针（已完成）

新增 `scripts/health-watch.ps1`（UTF-8 BOM，PS 5.1 兼容），四项检查 + 可选 Webhook：

| 检查 | 判定 | 实测 |
|---|---|---|
| health | `GET /api/v1/health` 200 且 `status=ok` | 通过 |
| disk | 指定盘剩余 ≥ 阈值（默认 15%） | D 盘 57.9%，通过 |
| containers | 前缀匹配的容器无 exited/unhealthy | 4 个容器，通过 |
| certificate | 指定域名 443 证书剩余 ≥ 14 天（`-Domain` 留空则跳过） | 待域名确定后启用 |

告警链路已实测：`-ForceFail` 注入失败 → 退出码 1 → Webhook 收到 JSON（`msgtype=text`），中文内容正常；日志按行追加到 `D://MathHubBackups//health-watch.log`。过程中修复了 PS 5.1 字符串 body 按 ASCII 编码导致中文变 `?` 的问题（改为显式 UTF-8 字节）。

### 12.3 备份任务重试（已完成）

- `scripts/register-backup-task.ps1` 增加 `-RestartCount 3 -RestartInterval 5 分钟`，并保留 `StartWhenAvailable`、电池策略与 2 小时上限。
- 已按 `-CurrentUser` 重新注册「MathHub Daily Backup」：`RestartCount=3`、`RestartInterval=PT5M`。
- 手动触发一次：`LastTaskResult=0`，生成新备份 `D://MathHubBackups//20261109-181944`。

### 12.4 TLS 与 XFF 预演（已完成，隔离环境）

用 `mathhub-prod-web` 镜像起临时 Nginx（8089/8443）+ 7 天自签证书，配置与 `examples/nginx-https.conf.example` 同构，验证后已删除容器与临时目录：

| 验证项 | 结果 |
|---|---|
| `nginx -t` | 语法与配置检查通过 |
| HTTP → HTTPS | `301`，`Location: https://127.0.0.1/` |
| HSTS | `Strict-Transport-Security: max-age=31536000`（无 `includeSubDomains`） |
| 安全头 | `X-Content-Type-Options: nosniff`、`X-Frame-Options: SAMEORIGIN` |
| TLS 版本 | `TLSv1.3`，`TLS_AES_256_GCM_SHA384` |
| XFF 覆盖 | 客户端伪造 `X-Forwarded-For: 1.2.3.4`，上游只收到 `172.17.0.1`（代理自身地址），伪造值被丢弃 |

`WEB_BIND=127.0.0.1` 与 `SESSION_COOKIE_SECURE=true` 属窗口内配置项，将在第 5.2 节步骤 2 应用并当场验证，不在预演中改动生产 `.env`。

### 12.5 仍未完成（依赖外部输入或人工操作）

| 项 | 依赖 | 说明 |
|---|---|---|
| D1 域名解析、D2 验证方式 | 域名与 DNS/校园网策略 | 决定 HTTP-01 / DNS-01 / 学校 CA，以及证书检查的 `-Domain` 参数 |
| Docker 登录自启 | 人工在 Docker Desktop 勾选 | Settings → General → “Start Docker Desktop when you sign in”；并保留计划任务重试作为兜底 |
| 窗口日期与值班人 | 项目负责人 | 建议工作日晚 22:00–23:00，预留 60 分钟 |
| 生产演示数据 | 决策 | 见 12.1 的“发现”，需确认是否在窗口前导入并再次备份 |


### 12.6 评审决议与剩余输入（2026-11-09）

- **生产演示数据**：采用方案 A′（受控播种），不整库导入；窗口前完成并二次备份，HTTPS 验收第 5 项（登录→课程→上传→发布→AI 问答）才有真实内容。
- **D1/D2**：域名与证书验证方式需项目负责人提供；优先校园网子域 + Let's Encrypt（80 可达 HTTP-01，否则 DNS-01）；不可行则学校 CA，并在验收记录标注“内网证书、客户端需信任根证书”。
- **D5**：暂定 **2026-11-11 22:00–23:00**，60 分钟窗口；需在 11-10 12:00 前确认，否则顺延。
- **D4**：探针频率定为 **5 分钟**；Webhook 地址待提供，未提供前先以 `-LogPath` 方式注册，告警链路不算闭环。
- **Docker 自启**：仍需人工在 Docker Desktop 勾选 “Start Docker Desktop when you sign in”，计划任务失败重试已作为兜底。
- **生产播种步骤（窗口前，非窗口内）**：
  1. `backup.ps1` 生产备份并记下目录；
  2. 生产管理员创建 `demo-teacher` / `demo-student`（唯一强密码，不入库）；
  3. demo-teacher 创建 `DEMO-2026` 课程，上传开发库同名 PDF/DOCX/PPTX，发布并确认解析/索引成功；
  4. 加入 demo-student，学生提问一次生成会话与引用；
  5. 管理员抽查课程/资源/会话/审计，再备份一次；
  6. 记录演示账号与资源清单（密码只放密码管理器）。


## 13. 窗口前剩余项执行细则（2026-11-09）

> 本节在宿主机 PowerShell 执行；尖括号为占位符。每完成一项，把命令、输出与截图记入第 6/9 节。

### 13.1 D1/D2：域名、解析与 80/443 可达性

需要在 11-10 前拿到实际域名与其 DNS 控制权，然后按下面顺序判定验证方式：

~~~powershell
$domain = "mathhub.<学校域名>"

# 1) 公网解析：必须返回本机公网 IP；校园内网 DNS 结果不算公网可达
Resolve-DnsName $domain -Type A -Server 223.5.5.5
Resolve-DnsName $domain -Type AAAA -Server 223.5.5.5

# 2) 本机公网出口 IP（与 DNS 记录对照）
curl.exe -s https://ifconfig.me/ip

# 3) 80/443 是否可从公网到达（本机测试只能证明本机路由，需再用手机 4G 复测）
Test-NetConnection $domain -Port 80
Test-NetConnection $domain -Port 443
~~~

判定：

| 结果 | D2 方式 | 后续动作 |
|---|---|---|
| 80 可从公网到达 | HTTP-01 | 停宿主机 Nginx 释放 80 → certbot certonly --standalone -d <域名> → 再装 TLS 配置；或仅 80 临时 vhost + --webroot |
| 80 不可达但 DNS 可改 TXT | DNS-01 | certbot 的 DNS 插件/手动 hook；在 DNS 控制台添加 _acme-challenge TXT；无需公网 80 |
| 无公网解析/无 DNS 控制 | 学校 CA | 安装内部 CA 证书；验收记录标注“内网证书，客户端需信任根证书”，HSTS 仍可开但仅对该域名 |

> 不要把引用证书的 TLS 配置先装上再申请证书，nginx -t 会因证书不存在而失败（已写入第 5.2 节硬约束）。

### 13.2 D4：Webhook 告警与 5 分钟探针

先创建告警接收端（企业微信/钉钉机器人或自建 HTTP），拿到 URL 后：

~~~powershell
$url = "<webhook-url>"
$payload = @{ msgtype = "text"; text = @{ content = "MathHub 告警链路测试 $(Get-Date -Format 'yyyy-MM-dd HH:mm')" } } | ConvertTo-Json -Depth 4
$bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)
Invoke-WebRequest -Uri $url -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes -UseBasicParsing
# 预期：机器人收到一条中文测试消息
~~~

探针自测（强制失败，不依赖真实故障）：

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\Codex\Projects\MathHub\scripts\health-watch.ps1" -ForceFail -WebhookUrl $url
# 预期：退出码 1，机器人收到 [MathHub] 监控告警
~~~

注册 5 分钟计划任务：

~~~powershell
$script = "D:\Codex\Projects\MathHub\scripts\health-watch.ps1"
$args = '-NoProfile -ExecutionPolicy Bypass -File "' + $script + '" -BaseUrl http://127.0.0.1:8081 -ContainerPrefix mathhub-prod -DiskDrive D -WebhookUrl "' + $url + '" -LogPath "D:\MathHubBackups\health-watch.log"'
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $args
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 5)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "MathHub Health Watch" -Action $action -Trigger $trigger -Settings $settings -Description "MathHub 5-minute health/disk/container/certificate probe" -Force
Get-ScheduledTaskInfo -TaskName "MathHub Health Watch" | Select-Object LastRunTime,LastTaskResult,NextRunTime
~~~

HTTPS 窗口完成后，把任务的 -BaseUrl 改为 https://<域名> 并增加 -Domain <域名>，重新注册同一任务；确认第二天日志有记录、LastTaskResult=0。

### 13.3 D5：窗口与值班确认

- 确认窗口为 **2026-11-11（周三）22:00–23:00**，预留 60 分钟；如调整，在 11-10 12:00 前更新第 9 节。
- 值班：项目负责人（窗口执行 + 回滚决策）、备份/回滚人 1 名、观察人 1 名；约定电话/群。
- 11-10 完成 T-1 备份并异地复制；通知使用者“22:00 起 10–20 分钟可能无法登录/访问，Cookie 会因 Secure 变更要求重新登录”。
- 窗口内不写代码、不新增未演练步骤。

### 13.4 Docker 登录自启（人工）

1. 打开 Docker Desktop → Settings → General → 勾选 **Start Docker Desktop when you sign in**，Apply & Restart。
2. 注销/重新登录 Windows（或重启）后确认 docker info 可用；若不能重启，至少确认设置已保存，并依赖计划任务 RestartCount=3 兜底。
3. 重新登录后手动触发一次备份：Start-ScheduledTask "MathHub Daily Backup"，确认 LastTaskResult=0。

### 13.5 生产演示数据（A′ 受控播种，窗口前完成）

> 不整库导入开发库；以下步骤保留生产 admin 账号，只新增干净演示账号与业务内容。演示密码只放密码管理器。

**步骤 1：生产备份（两次备份的第一次）**

~~~powershell
cd D:\Codex\Projects\MathHub
.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups
# 记录新目录（形如 D:\MathHubBackups\20261109-XXXXXX）并检查 manifest.json 四件套
~~~

**步骤 2：创建演示账号**

浏览器打开 http://localhost:8081 → 用生产 admin 登录 → 管理台 → 账号与角色 → 创建：
- demo-teacher（角色：教师；显示名：演示教师）
- demo-student（角色：学生；显示名：演示学生）

密码用随机 12+ 位，立即存入密码管理器；不要写入仓库/文档。若账号已存在则跳过创建并复用。

**步骤 3：创建课程并上传样本**

1. demo-teacher 登录 → /teacher 或 /teacher/resources → 创建课程：
   - 编码：DEMO-2026
   - 名称：数学建模演示课程
2. 在 /teacher/resources 选择该课程，依次上传以下开发库样本（文件在 backend\var\uploads\）：
   - 0a683bd4-a7db-4f7b-889e-6ab55683a8be.docx → 标题 双端联调讲义
   - 2c46d2a6-9495-4a8f-ac58-9843a4701731.pptx → 标题 灵敏度分析与论文结构
   - 4fb75715-d0d7-47d6-8d2f-c9a4b4520f27.pdf → 标题 线性规划预览验证
   - 可选：4e1b3cdb-0dad-42e7-aa15-b819fbaa8fb6.docx、888310f1-bea1-4987-b367-196edeb96242.pdf
3. 逐个点击“发布”，等待状态变为“已发布”；若失败，先查看解析原因并重试，不要继续后面的验收。

**步骤 4：加入学生成员**

管理员或 demo-teacher 打开课程详情 → 成员管理 → 添加 demo-student（学生角色），确认成员列表出现该账号。也可在 /admin/courses → DEMO-2026 → 添加成员。

**步骤 5：生成一次 AI 会话与引用**

demo-student 登录 → /student/assistant → 提问：
- 线性规划的标准形和约束条件是什么？
- 预期：回答带引用；若有 PDF/PPTX，引用应显示页码/幻灯片编号。

**步骤 6：第二次备份与证据**

~~~powershell
.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups
docker exec mathhub-prod-mysql mysql -umathhub -pmathhub-dev-only mathhub -N -B -e "select 'users',count(*) from users union all select 'courses',count(*) from courses union all select 'members',count(*) from course_members union all select 'resources',count(*) from resources union all select 'chunks',count(*) from resource_chunks union all select 'sessions',count(*) from chat_sessions;"
~~~

预期：users ≥ 3、courses ≥ 2、members ≥ 1、resources ≥ 3、chunks > 0、sessions ≥ 1。截图首页/课程详情/AI 回答，记录到验收清单。

### 13.6 窗口前完成判据

全部满足才进入窗口：

- [ ] 域名解析与 80/443 公网可达性已记录，D2 方式已选择（HTTP-01/DNS-01/学校 CA）。
- [ ] Webhook 测试消息收到，探针 -ForceFail 告警收到，5 分钟任务已注册且 LastTaskResult=0。
- [ ] 窗口日期/值班人在第 9 节确认，T-1 备份与异地副本完成。
- [ ] Docker 登录自启已勾选；重新登录后备份任务 LastTaskResult=0。
- [ ] A′ 播种完成并二次备份；生产 DEMO-2026 可登录、资源已发布、AI 会话有引用。
- [ ] 生产 .env 尚未改 Secure/Cookie（窗口内步骤 2 才改）。


## 14. 毕设简化决议（2026-11-09）

> 结论：不执行 B5 公网 HTTPS/证书/部署窗口。答辩演示使用开发栈（前端 5173 + 后端 8080），生产 compose 保持单机 HTTP 8081 作为部署冒烟；HTTPS、Redis、Prometheus 全部标记为可选未来工作。

| 项 | 毕设范围 |
|---|---|
| 单机 Docker Compose + Nginx 反代 | 保留，HTTP 8081 |
| 备份/恢复 | 保留（计划任务 + 已做恢复演练） |
| 日志轮转/健康检查 | 保留 |
| 公网 HTTPS/域名/证书 | 不做（可选，见本文件前文） |
| Redis 共享会话/限速 | 不做（单实例边界已写在验收清单 13.4） |
| Prometheus/Grafana | 不做；health-watch.ps1 保留为可选工具，不注册计划任务 |
| 生产业务数据 | 演示用开发库；8081 只做部署冒烟，不要求完整数据 |
| 部署窗口 | 取消（无停机操作） |

后续若要做公网部署，按本文件第 2–5 节恢复执行即可，不影响当前毕设演示。
