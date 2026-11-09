# MathHub B5 部署窗口操作清单

> 版本 v0.1（2026-11-09）· 状态：待评审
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

不新增依赖，用现成能力组合：

- 健康探针：外部定时 `curl -f http://127.0.0.1:8081/api/v1/health`，失败 3 次告警；
- 磁盘：`Get-PSDrive D` 阈值 15%；
- 容器：`docker ps --filter health=unhealthy` 非空告警；
- 证书：`openssl s_client -connect <域名>:443 -servername <域名>` 解析 `notAfter`，剩余 < 14 天告警；
- 日志：沿用 json-file 轮转，错误检索用 `docker compose logs --since 24h backend | Select-String ERROR`。

### 4.4 备份与恢复演练（窗口前必做）

| 步骤 | 命令 | 预期 |
|---|---|---|
| 生成备份 | `.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups` | 生成 `sql/manifest.json/chroma/uploads` 四件套，退出码 0 |
| 校验清单 | 打开 `manifest.json` 核对文件大小与哈希 | 与磁盘文件一致 |
| 恢复演练（在另一套 compose 项目名或测试库） | `.\scripts\restore.ps1 -BackupPath ... -Force` | 恢复后 `/api/v1/health` 200、课程数与备份前一致 |

> 恢复演练必须在窗口前完成一次；窗口内不做首次恢复尝试。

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
| 5 | 安装/更新宿主机 Nginx 配置 | 以 `docs/examples/nginx-https.conf.example` 为模板替换域名与证书路径 | `nginx -t` 通过 | `nginx -t` 失败则不 reload |
| 6 | 申请/安装证书 | `certbot certonly --nginx -d <域名>`（或放置学校 CA 证书） | 证书文件存在且未过期 | 保留旧配置，回滚第 5 步 |
| 7 | reload Nginx | `nginx -s reload` | `curl -I http://<域名>` 返回 301 到 https | 回滚第 5/6 步 |
| 8 | 若 D3 选 ②：启动 Redis 并切换会话/限速 | `docker compose -f docker-compose.prod.yml up -d redis` + 重建 backend | redis healthy；登录后重启 backend 仍在线 | 停 redis、`spring.session.store-type` 回退、重建 backend |
| 9 | 全链路冒烟 | 见 5.3 | 全部通过 | 按项回滚 |
| 10 | 恢复观察 | 保持窗口内 15 分钟盯日志 | 无 5xx 突增 | 触发全量回滚 |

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
D1 域名：            ______________________
D2 证书来源/续期：    ______________________
D3 Redis：            □ 不引入   □ 引入（负责人：______，实现轮次：B5.1）
D4 监控：             □ 最低     □ Prometheus + Grafana
D5 窗口时间/停机：    ______________________
D6 入口拓扑：         ______________________
备份位置/校验人：      ______________________
回滚负责人：          ______________________
```

---

## 10. 与其它文档的关系

- 日常部署、备份、日志、HTTPS 建议：见 [Deployment.md](Deployment.md) 第 6、8、9 节。
- 生产入口样例与 XFF 覆盖写法：见 [examples/nginx-https.conf.example](examples/nginx-https.conf.example)。
- 验收证据与已知边界：见 [Acceptance-Checklist.md](Acceptance-Checklist.md) 第 9–13 节。
- 分页 legacy 分支移除闸门（D5）：见 [Pagination-Contract.md](Pagination-Contract.md) 第 13 节。
