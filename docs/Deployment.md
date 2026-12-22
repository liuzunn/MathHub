# MathHub 生产部署与运维手册（Phase 8，2026-11 运维增补）

适用对象：毕设作者、答辩演示操作者、指导教师验收。
适用环境：Windows 10/11 + Docker Desktop（WSL2 后端）单机部署。
本手册与 `docs/MathHub-实施文档.md`（下称"实施文档"）第 9、10 节对应；容器与反向代理配置由 `docker-compose.prod.yml`、`frontend/nginx.conf` 提供，本手册只描述使用方式，不重复其配置细节。

## 1. 部署架构

```mermaid
flowchart LR
    U["浏览器<br/>http://localhost:8081"] --> W["web 容器<br/>Nginx :80"]
    W -->|"静态资源 (Vue 3 构建产物)"| S["/usr/share/nginx/html"]
    W -->|"/api/* 反向代理"| B["backend 容器<br/>Spring Boot :8080"]
    B --> DB[("MySQL 8.4<br/>mathhub-prod-mysql-1")]
    B -->|"HTTP 内网调用 + X-MathHub-Internal-Key"| A["ai-service 容器<br/>FastAPI :8000"]
    A --> CH[("Chroma 向量库<br/>mathhub-prod_ai-data")]
    B --> UP[("上传文件<br/>mathhub-prod_uploads")]
    A -->|"host.docker.internal:11434"| O["宿主 Ollama<br/>nomic-embed-text / qwen2.5:7b"]
```

要点：

- 对外只发布 web 容器的 8081 端口；浏览器只访问 http://localhost:8081，业务接口统一走 /api。
- backend、mysql、ai-service 只在 Compose 内部网络互通，不发布到宿主机。
- Ollama 运行在 Windows 宿主上，容器通过 host.docker.internal 访问；GPU 只服务于宿主 Ollama，容器不需要 GPU。
- MySQL 是权限与业务元数据的事实源；Chroma 只保存向量与引用元数据，上传文件与 Chroma 都落在命名卷中。

### 1.1 服务、容器与数据卷

| 组件 | 服务名（Compose） | 容器名 | 对外端口 | 数据卷与容器内路径 |
|---|---|---|---|---|
| Web / Nginx | web | mathhub-prod-web-1 | 8081 → 80 | 无（静态文件在镜像内） |
| 业务 API | backend | mathhub-prod-backend-1 | 不发布（内网 8080） | mathhub-prod_uploads → /data/uploads |
| MySQL | mysql | mathhub-prod-mysql-1 | 不发布（内网 3306） | mathhub-prod_mysql-data → /var/lib/mysql |
| AI 服务 | ai-service | mathhub-prod-ai-service-1 | 不发布（内网 8000） | mathhub-prod_ai-data → /data（Chroma 在 /data/chroma） |

Compose 文件：仓库根 `docker-compose.prod.yml`，顶层 `name: mathhub-prod`。容器名由 Compose 项目名自动生成：默认项目下为 `mathhub-prod-<service>-1`；卷名仍为 `mathhub-prod_*`。当前验收栈使用 `-p mathhub-accept`，容器名为 `mathhub-accept-<service>-1`，请以 `docker compose ... ps` 为准；如果修改了项目名，备份脚本的 -Project 参数也要同步修改。

## 2. 前提条件

| 项目 | 要求 | 自查命令 |
|---|---|---|
| 操作系统 | Windows 10/11，已安装 Docker Desktop 并启用 WSL2 后端 | `docker version` 能看到 Server 段 |
| Docker Compose | Compose v2（命令为 docker compose，不是 docker-compose） | `docker compose version` |
| CPU / 内存 | 建议 4 核以上、8 GB 以上内存；构建时占用较高 | 任务管理器 |
| 磁盘 | 建议至少 20 GB 可用（镜像、构建缓存、上传文件、备份另计） | `docker system df` |
| 端口 | 8081 未被占用 | `netstat -ano` 后查找 8081 端口 |
| 宿主 Ollama | 已安装并启动，两个模型已拉取 | `ollama --version`、`ollama list` |
| Ollama 监听 | 容器能经 host.docker.internal 访问（见 10.3 节） | `curl http://127.0.0.1:11434/api/tags` |
| 网络 | 首次构建需联网拉取 Docker/Maven/npm/PyPI 依赖 | 浏览器可访问依赖源 |
| 环境变量 | 仓库根存在 .env（从 .env.example 复制，勿提交） | `Test-Path .env` |
| PowerShell | 5.1 或 7；脚本以 UTF-8 BOM 保存，中文提示可正常显示 | `$PSVersionTable.PSVersion` |
| Git（可选） | 用于在备份 manifest 中记录提交号 | `git --version` |

拉取 Ollama 模型（在宿主 PowerShell 执行）：

```powershell
ollama pull nomic-embed-text
ollama pull qwen2.5:7b
ollama list
```

## 3. 环境变量

所有变量放在仓库根 .env；Docker Compose 会自动读取该文件。修改 .env 后需要执行 `docker compose -f docker-compose.prod.yml up -d` 让容器按新环境变量重建；只执行 restart 不会重新读取 .env。

| 变量 | 用途 | 示例 | 生产是否必填 |
|---|---|---|---|
| DATABASE_USERNAME | Spring Boot 连接 MySQL 的业务账号，同时用于初始化 MySQL 用户 | mathhub | 建议显式设置（有默认值） |
| DATABASE_PASSWORD | 业务账号密码，同时用于初始化 MySQL 用户 | 强随机密码 | 必填（不要使用示例值） |
| MYSQL_ROOT_PASSWORD | MySQL root 密码；备份脚本用它执行 mysqldump | 强随机密码 | 必填 |
| MYSQL_PORT | 开发栈发布到宿主机的 MySQL 端口 | 3306 | 生产不使用（生产不发布 MySQL 端口） |
| AUTH_BOOTSTRAP_ADMIN_ENABLED | 是否在启动时创建首个管理员 | 首次 true，之后 false | 首次部署必填 true |
| AUTH_BOOTSTRAP_ADMIN_USERNAME | 首个管理员用户名 | admin | 首次部署必填 |
| AUTH_BOOTSTRAP_ADMIN_PASSWORD | 首个管理员密码（至少 12 位） | 强随机密码 | 首次部署必填 |
| AUTH_BOOTSTRAP_ADMIN_DISPLAY_NAME | 首个管理员显示名 | 系统管理员 | 可选 |
| AI_INTERNAL_KEY | backend 与 ai-service 的服务间密钥，两端必须一致 | 至少 32 位随机串 | 必填 |
| OLLAMA_BASE_URL | 容器访问宿主 Ollama 的地址 | http://host.docker.internal:11434 | 建议显式设置（有默认值） |
| OLLAMA_EMBED_MODEL | 嵌入模型名，需与宿主已拉取模型一致 | nomic-embed-text | 建议显式设置 |
| OLLAMA_CHAT_MODEL | 对话模型名，需与宿主已拉取模型一致 | qwen2.5:7b | 建议显式设置 |
| WEB_PORT | web 容器发布到宿主机的端口 | 8081 | 可选（默认 8081） |
| SESSION_COOKIE_SECURE | 会话 Cookie 是否仅 HTTPS 发送 | 本机 HTTP 演示为 false；HTTPS 部署为 true | 可选（默认 false） |
| AUTH_TRUST_FORWARDED_FOR | 是否信任 `X-Forwarded-For` 作为登录限速来源 | HTTPS 反向代理覆盖该头时为 true；直连时 false | 可选（默认 false） |
| AUTH_LOGIN_MAX_ATTEMPTS / WINDOW / BLOCK | 登录失败限速：阈值 / 统计窗口 / 锁定时间 | 5 / PT10M / PT5M | 可选（有默认值） |
| WEB_BIND | web 端口绑定的宿主地址 | 本机演示 0.0.0.0；HTTPS 前置代理时 127.0.0.1 | 可选（默认 0.0.0.0） |
| UPLOAD_STORAGE_PATH | 本地开发的资源存储目录 | ./var/uploads | 生产不需要（compose 固定为 /data/uploads） |
| UPLOAD_MAX_FILE_BYTES | 本地开发的单文件大小上限（字节） | 52428800 | 生产不需要（compose 使用后端默认 50 MB） |

由 compose 固定、无需写入 .env 的变量（便于核对）：

| 变量 | 生产固定值 | 说明 |
|---|---|---|
| DATABASE_URL | jdbc:mysql://mysql:3306/mathhub?useUnicode=true&characterEncoding=utf8&serverTimezone=UTC | 指向 Compose 网络内的 mysql 服务 |
| AI_SERVICE_URL | http://ai-service:8000 | 指向 Compose 网络内的 ai-service |
| UPLOAD_STORAGE_PATH | /data/uploads | 对应 mathhub-prod_uploads 卷 |
| CHROMA_PATH | /data/chroma | 对应 mathhub-prod_ai-data 卷 |

注意事项：

- MYSQL_ROOT_PASSWORD 只在 MySQL 数据卷首次初始化时生效。数据卷已存在后再改 .env 不会修改数据库里的 root 密码，但备份脚本读取的是 .env 或环境变量，会导致 mysqldump 认证失败。部署时就要确定密码并妥善保存；确需改密时用 `ALTER USER` 修改数据库密码，并同步更新 .env。
- AI_INTERNAL_KEY 由 compose 同时注入 backend 与 ai-service；轮换时改 .env 后执行 `up -d` 重建两个容器。
- 首个管理员只在用户名不存在时创建；登录成功后建议把 AUTH_BOOTSTRAP_ADMIN_ENABLED 改为 false 并 `up -d` 重建 backend，避免长期保留引导配置。
- .env 属于敏感文件，已在 .gitignore 中忽略；不要用截图或提交记录公开真实密码。

## 4. 首次构建与启动

在仓库根目录执行（PowerShell）：

```powershell
cd D:\Codex\Projects\MathHub

# 1) 准备环境变量（已存在 .env 则跳过复制，直接编辑）
Copy-Item .env.example .env

# 2) 按第 3 节修改 .env：数据库密码、AI_INTERNAL_KEY、Ollama 配置、首个管理员

# 3) 校验变量展开与 compose 语法（可选但推荐）
docker compose -f docker-compose.prod.yml config

# 4) 构建并启动（首次构建需要联网拉取依赖，视网络情况需要数分钟到十几分钟）
docker compose -f docker-compose.prod.yml up -d --build

# 5) 查看状态：应看到 4 个容器 running，只有 web 显示 8081->80
docker compose -f docker-compose.prod.yml ps
```

预期结果：

- 四个容器 mathhub-prod-mysql-1 / mathhub-prod-ai-service-1 / mathhub-prod-backend-1 / mathhub-prod-web-1 均为 running。
- mysql 的健康检查通过后 backend 才启动（compose 已配置 depends_on: service_healthy）。
- 访问 http://localhost:8081 能看到登录页；访问 http://localhost:8081/api/v1/health 返回包含 "status":"ok" 的 JSON。
- 首次登录使用 AUTH_BOOTSTRAP_ADMIN_* 配置的账号；登录成功后按第 3 节关闭引导开关。

停止与清理：

```powershell
# 停止并删除容器与网络，保留数据卷（数据不丢）
docker compose -f docker-compose.prod.yml down

# 重新启动
docker compose -f docker-compose.prod.yml up -d

# 危险：同时删除数据卷（数据库、上传文件、Chroma 全清空）
docker compose -f docker-compose.prod.yml down -v
```

## 5. 访问入口与验证

| 用途 | 地址 | 说明 |
|---|---|---|
| 门户首页 | http://localhost:8081 | 前端单页应用入口 |
| 健康检查 | http://localhost:8081/api/v1/health | 经 Nginx 反代到 backend |
| AI 服务 | 不对外 | 仅 backend 经内网 http://ai-service:8000 调用 |
| MySQL | 不对外 | 仅 backend 经内网 mysql:3306 连接 |

验证端口暴露面（答辩时可演示）：`docker compose -f docker-compose.prod.yml ps` 的 PORTS 列中，只有 mathhub-prod-web-1 出现 8081；其余三个容器不应出现宿主机端口映射。

## 6. 日常运维命令

以下命令均在仓库根目录执行。

| 操作 | 命令 |
|---|---|
| 查看状态 | `docker compose -f docker-compose.prod.yml ps` |
| 查看全部日志 | `docker compose -f docker-compose.prod.yml logs -f --tail=200` |
| 跟踪后端日志 | `docker compose -f docker-compose.prod.yml logs -f --tail=200 backend` |
| 跟踪 AI 服务日志 | `docker compose -f docker-compose.prod.yml logs -f --tail=200 ai-service` |
| 查看最近 1 小时日志 | `docker compose -f docker-compose.prod.yml logs --since 1h backend` |
| 重启单个服务 | `docker compose -f docker-compose.prod.yml restart backend` |
| 停止并保留数据 | `docker compose -f docker-compose.prod.yml down` |
| 启动 | `docker compose -f docker-compose.prod.yml up -d` |
| 重新构建并启动 | `docker compose -f docker-compose.prod.yml up -d --build` |
| 进入 MySQL 排查（本机） | `docker exec -it mathhub-prod-mysql-1 mysql -u root -p` |
| 资源占用 | `docker stats --no-stream` |
| 磁盘占用 | `docker system df` |

注意：`docker compose ... down -v` 会删除三个命名卷，属于清库操作；执行前必须先备份。

## 7. 升级与回滚

升级步骤：

```powershell
# 1) 先做一次完整备份（见第 8 节）
.\scripts\backup.ps1

# 2) 拉取新代码（或切换到目标 tag/提交）
git pull

# 3) 只重建有变化的镜像并重启
docker compose -f docker-compose.prod.yml up -d --build

# 4) 观察后端启动与数据库迁移日志
docker compose -f docker-compose.prod.yml logs -f --tail=200 backend
```

说明：

- 数据库结构迁移由 Flyway 在 backend 启动时执行。升级前必须备份，升级后核对 http://localhost:8081/api/v1/health 与核心页面。
- 回滚：切回上一版本代码后重新 `up -d --build`；如果新版本已执行不兼容的数据库迁移，需要用升级前的备份恢复（第 8.4 节），因此升级前备份不可省略。
- 更换 OLLAMA_EMBED_MODEL 会改变向量维度，已有 Chroma 索引可能失效；正确做法是备份 → 修改模型 → 重建后端/索引流程重新解析资源（以当前资源发布流程为准），不要直接混用两套向量的索引。

## 8. 备份与恢复

### 8.1 备份产物

`scripts/backup.ps1` 默认输出到仓库根 `backups` 目录（已在 .gitignore 中忽略），每次生成一个时间戳子目录：

| 文件 | 内容 |
|---|---|
| mathhub.sql | MySQL 库 mathhub 的逻辑备份（mysqldump --single-transaction --routines --triggers） |
| uploads.tgz | 卷 mathhub-prod_uploads 的完整打包（课程资源文件） |
| chroma.tgz | 卷 mathhub-prod_ai-data 的完整打包（Chroma 向量索引） |
| manifest.json | 备份时间、四个容器状态、文件大小与 SHA256、Git 提交、卷名与恢复命令提示 |

备份包含用户表（密码哈希）、聊天记录、上传文件与向量索引，属于敏感数据：不要放进公开网盘，建议放在本机受控目录或加密磁盘，并控制访问权限。

### 8.2 执行备份

```powershell
# 默认输出到 .\backups\<yyyyMMdd-HHmmss>\
.\scripts\backup.ps1

# 指定备份根目录（建议不要放在系统盘或仓库目录）
.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups

# 若 compose 顶层 name 不是 mathhub-prod，需要同步指定项目名
.\scripts\backup.ps1 -Project mathhub-prod
```

脚本行为：

- 先检查 Docker 引擎、MySQL 容器运行状态与两个数据卷是否存在，全部通过后才创建备份目录。
- 首次打包会拉取 alpine 镜像（需联网），脚本会提前提示。
- 任一步失败都会以退出码 1 结束，并删除本次不完整的备份目录；计划任务可以据此报警。
- 成功时打印各文件大小与恢复命令。

常见失败原因：Docker Desktop 未启动、MySQL 容器未运行、MYSQL_ROOT_PASSWORD 与数据库实际密码不一致、alpine 镜像拉取失败、磁盘空间不足、备份目录所在磁盘未在 Docker Desktop 文件共享中开放。

### 8.3 每日备份与保留策略

建议用 Windows 计划任务每日凌晨执行一次备份，并至少保留 7 份日常备份与 4 份周备份，其中一份放在另一块磁盘或移动介质。

仓库已提供三段式脚本，避免把一长串命令写进计划任务：

| 脚本 | 作用 |
|---|---|
| `scripts/backup.ps1` | 单次备份（MySQL + uploads + Chroma + manifest） |
| `scripts/prune-backups.ps1` | 清理过期备份；默认只预演，`-Apply` 才删除 |
| `scripts/daily-backup.ps1` | 供计划任务调用：备份 → 清理 → 追加 `backup.log` |
| `scripts/register-backup-task.ps1` | 注册/注销计划任务 |

首次注册（二选一）：

```powershell
# 有管理员权限：每天 02:30，最高权限运行
.\scripts\register-backup-task.ps1 -BackupRoot "D:\MathHubBackups" -KeepDays 14

# 没有管理员权限：注册为当前用户任务，只在该账号登录时运行
.\scripts\register-backup-task.ps1 -CurrentUser -BackupRoot "D:\MathHubBackups" -KeepDays 14
```

立即验证一次并查看结果：

```powershell
Start-ScheduledTask -TaskName "MathHub Daily Backup"
Get-ScheduledTaskInfo -TaskName "MathHub Daily Backup"   # LastTaskResult 应为 0
Get-Content "D:\MathHubBackups\backup.log" -Tail 20 -Encoding UTF8
```

清理旧备份前先预演，确认列表无误再加 `-Apply`：

```powershell
.\scripts\prune-backups.ps1 -BackupRoot "D:\MathHubBackups" -KeepDays 14
.\scripts\prune-backups.ps1 -BackupRoot "D:\MathHubBackups" -KeepDays 14 -Apply
```

注销任务：

```powershell
.\scripts\register-backup-task.ps1 -Unregister
```

注意：

- 计划任务运行时 Docker Desktop 必须已启动，建议把 Docker Desktop 设为开机自启，并将任务安排在日常登录之后。
- 备份期间尽量避免教师上传/删除文件，以免卷内容与数据库元数据短暂不一致。
- `backup.log` 超过 5 MB 会自动改名为 `backup.log.1`；日志本身不含密码，但 manifest 含容器名与卷名，按内部资料保管。

### 8.4 恢复演练（答辩可演示）

恢复会覆盖当前数据库、上传文件与向量索引；执行前先对当前状态再做一次备份。

```powershell
cd D:\Codex\Projects\MathHub

# 1) 确认生产栈已启动（至少 MySQL 容器在运行）
docker compose -f docker-compose.prod.yml up -d

# 2) 建议先停止应用容器，避免恢复过程中写入旧数据
docker compose -f docker-compose.prod.yml stop backend ai-service

# 3) 执行恢复（必须带 -Force 显式确认覆盖）
.\scripts\restore.ps1 -BackupPath .\backups\20261106-103000 -Force

# 4) 重启应用容器，使恢复后的数据生效
docker compose -f docker-compose.prod.yml restart backend ai-service

# 5) 查看日志确认无异常
docker compose -f docker-compose.prod.yml logs --tail=100 backend ai-service
```

脚本行为与安全阀：

- 校验备份目录中 mathhub.sql、uploads.tgz、chroma.tgz、manifest.json 均存在且非空，并用 manifest 中的字节数校验文件完整性；manifest 不可解析时拒绝执行。
- 先恢复两个数据卷（清空卷内旧内容再解包），再导入 mathhub.sql。
- 缺少 -Force 时直接报错退出；任何一步失败都以非 0 退出码结束，不会假装成功。
- 检测到 backend/ai-service 仍在运行时会打印警告并建议先停止（脚本继续执行）。
- 卷不存在时会自动创建同名卷，适用于换机恢复。
- 恢复完成后提示重启 backend 与 ai-service，并打印恢复后校验清单。

恢复后校验清单：

1. 浏览器访问 http://localhost:8081，用备份前存在的账号登录成功。
2. 打开课程资源，文件可下载/预览（验证 uploads 卷）。
3. 在 AI 助手中提问，返回带引用的回答（验证 Chroma 卷与宿主 Ollama 均可用）。
4. 打开知识图谱页，节点与关系与备份时一致（验证 MySQL）。
5. 管理员用户列表、聊天记录与备份时一致。

### 8.5 换机 / 灾难恢复

1. 新机器安装 Docker Desktop（WSL2）与宿主 Ollama，拉取 nomic-embed-text、qwen2.5:7b。
2. 克隆仓库并创建 .env，使用与备份环境一致的数据库密码与 AI_INTERNAL_KEY（.env 不在备份内，需要单独保管）。
3. 首次启动，让 compose 创建三个命名卷：`docker compose -f docker-compose.prod.yml up -d --build`。
4. 停止应用容器：`docker compose -f docker-compose.prod.yml stop backend ai-service`。
5. 运行 `.\scripts\restore.ps1 -BackupPath <备份目录> -Force`。
6. 启动应用容器：`docker compose -f docker-compose.prod.yml start backend ai-service`（或 `up -d`），按 8.4 的清单校验。
7. 如果只恢复了 MySQL（没有 chroma.tgz），需要按资源发布流程重建向量索引；完整备份同时包含 chroma.tgz，正常情况无需重建。

### 8.6 备份完整性自查

- 打开 manifest.json 核对 createdAt、containers 状态、files 的 bytes 与 sha256。
- 手工校验某文件：`Get-FileHash .\backups\<目录>\mathhub.sql -Algorithm SHA256`，与 manifest 中的 sha256 对比。
- 定期（建议每月）在测试目录做一次恢复演练，确认备份真的可用，而不只是"看起来存在"。

## 9. 日志、隐私与安全

### 9.1 日志

- Nginx 访问日志只记录客户端地址、请求方法、$uri、状态码等，不记录查询串与请求体（见 `frontend/nginx.conf`）；因此不要把密码、令牌等敏感信息放在 URL 查询参数里。
- 后端业务代码不输出密码、会话 Cookie 与 AI_INTERNAL_KEY；排查问题时不要临时打开打印请求体的 DEBUG 日志，也不要把 .env 内容贴进日志或工单。
- 聊天问题会写入 chat_messages（属预期设计，用于会话历史与引用核对）；用户数据仅本人与管理员可见。提醒使用者不要输入身份证号、银行卡等无关敏感信息。
- 日志轮转：`docker-compose.prod.yml` 为四个服务统一设置 Docker `json-file` 驱动，`max-size=20m`、`max-file=5`，单容器最多约 100 MB；Nginx 的 access/error 日志改为写 stdout/stderr，由 Docker 统一轮转，不再在容器内无限增长。
- 查看：`docker compose -f docker-compose.prod.yml logs --tail=100 backend web`；确认轮转生效：`docker inspect mathhub-prod-web-1 --format '{{json .HostConfig.LogConfig}}'`。
- 分页兼容指标：`mathhub.pagination.legacy`（Micrometer Counter，tag `endpoint`）由后端记录，Nginx 已代理 `/actuator/`；仅 `ROLE_ADMIN` 可读。管理员登录后访问 `/actuator/metrics/mathhub.pagination.legacy` 可看到 COUNT 与端点标签，作为 D5 移除兼容分支的依据。

### 9.2 隐私与数据

- 备份文件包含用户密码哈希、聊天记录与课程资料，属于敏感数据；备份目录应使用受控账号与磁盘加密（如 BitLocker），并避免与开发机共享账号。
- 上传文件只保存在服务端卷中，通过受权的下载接口访问；不要把上传目录直接暴露为静态站点。
- MySQL 与 AI 服务不发布宿主机端口；如需临时排查，使用 `docker exec` 进入容器，不要长期开放端口。

### 9.3 生产环境 HTTPS（示例配置）

本机答辩演示使用 http://localhost:8081 即可，不启用 HTTPS。若部署到公网或校园网，仓库提供了宿主机 Nginx 的完整样例：[docs/examples/nginx-https.conf.example](examples/nginx-https.conf.example)。

步骤：

1. 申请证书（以 certbot 为例）：`sudo certbot certonly --nginx -d mathhub.example.edu.cn`，得到 `fullchain.pem` 与 `privkey.pem`。
2. 复制示例到宿主机 Nginx 配置目录，替换域名与证书路径；示例已包含 80→443 跳转、TLS 1.2/1.3、HSTS、登录入口 `limit_req`、上传 60 MB 上限与安全响应头。
3. 修改仓库根 `.env` 并重建容器：

   ```dotenv
   WEB_BIND=127.0.0.1
   WEB_PORT=8081
   SESSION_COOKIE_SECURE=true
   AUTH_TRUST_FORWARDED_FOR=true
   ```

   ```powershell
   docker compose -f docker-compose.prod.yml up -d
   ```

4. 用 `curl -I https://<域名>/` 确认 200、HSTS 与 `X-Frame-Options: SAMEORIGIN`；用浏览器登录，确认 Cookie 带 `Secure` 且刷新后会话保持。
5. 防火墙只放行 80/443；8081 仅监听 127.0.0.1，MySQL 与 AI 端口不对外。

注意：

- `AUTH_TRUST_FORWARDED_FOR=true` 的前提是反向代理用 `$remote_addr` 覆盖 `X-Forwarded-For`（示例已如此）。若代理使用 `$proxy_add_x_forwarded_for`，客户端可伪造来源地址绕过登录限速，此时应保持 false。
- 开启 `SESSION_COOKIE_SECURE` 后，任何 HTTP 访问都无法登录；证书续期与 HTTP 跳转要一起检查。
- 反向代理需放宽读取超时（示例 300 s），否则 AI 回答较慢时会 504。
- 从 HTTP 切到 HTTPS 后，旧会话 Cookie 会失效，用户需重新登录。

> 需要完整窗口化执行步骤（决策项、停机顺序、逐步回滚、冒烟与验收表）时，按 [Deployment-Window-B5.md](Deployment-Window-B5.md) 执行；本节只给配置要点。

## 10. 常见问题（FAQ）

### 10.1 浏览器打不开 http://localhost:8081

- 检查容器：`docker compose -f docker-compose.prod.yml ps`，确认 web 为 running 且显示 8081->80。
- 端口被占用：`netstat -ano | findstr :8081`。可改 .env 中 WEB_PORT（例如 8082），执行 `up -d` 后访问新端口。
- 查看 web 与 backend 日志：`docker compose -f docker-compose.prod.yml logs --tail=100 web backend`。

### 10.2 页面能开但接口 502 / 登录失败

- backend 可能还在启动或启动失败：看 `logs backend`，常见原因是 MySQL 尚未 healthy 或数据库密码与数据卷初始化时不一致。
- 确认 http://localhost:8081/api/v1/health 是否返回 200；若 Nginx 报 502，说明反代目标 backend 未就绪。

### 10.3 AI 提问报错或无检索结果（Ollama 相关）

- 先在宿主确认 Ollama 与模型：`ollama list` 能看到 nomic-embed-text 与 qwen2.5:7b；`curl http://127.0.0.1:11434/api/tags` 有响应。
- **提示“ollama 不是内部或外部命令”**：安装器只把 `D:\Develop\Ollama\App` 写进**用户 PATH**，已经打开的终端不会自动刷新。请新开一个 PowerShell 验证 `where ollama` 与 `ollama --version`；仍不行可先直接用完整路径 `D:\Develop\Ollama\App\ollama.exe list`，或重新登录 Windows。本项目在 2026-11-06 复验时 `where ollama` 解析到 `D:\Develop\Ollama\App\ollama.exe`、版本 0.40.14。
- **容器访问宿主 Ollama**：Windows + Docker Desktop 会把 `host.docker.internal` 转发到宿主回环地址，Ollama 保持默认 `127.0.0.1:11434` 即可被容器访问（本项目已实测：容器内调用 `/internal/retrieve` 返回 200）。只有使用非 Docker Desktop 的 Linux Docker，或转发被禁用时，才需要设置 `OLLAMA_HOST=0.0.0.0:11434` 并重启 Ollama；此时 Ollama 会监听所有网卡，校园网环境请配合防火墙限制来源。
- 查看 ai-service 日志：`docker compose -f docker-compose.prod.yml logs --tail=200 ai-service`，确认没有模型不存在、连接超时等错误。
- 更换模型后需要按第 7 节重建索引；只改 OLLAMA_CHAT_MODEL 通常无需重建向量索引。

### 10.4 首次构建慢或失败

- 首次构建需要拉取 Docker 基础镜像、Maven 依赖、npm 依赖与 Python 依赖；网络不稳定时重试 `up -d --build`。
- 本机已配置 Docker Desktop registry mirror；若拉取镜像仍失败，检查 Docker Desktop → Settings → Docker Engine 的 registry-mirrors。
- Maven/npm/PyPI 依赖走宿主网络，必要时配置代理或使用国内镜像源；构建日志会指出失败的具体依赖。
- 磁盘空间不足也会导致构建中途失败：`docker system df` 查看占用。

### 10.5 执行 down -v 后数据不见了

`down -v` 会删除 mathhub-prod_mysql-data、mathhub-prod_ai-data、mathhub-prod_uploads 三个卷。若还有可用备份，按 8.4 节恢复；若没有备份，数据无法找回。演示或排障时优先使用不带 -v 的 down。

### 10.6 备份脚本报错

| 报错/现象 | 处理 |
|---|---|
| 无法连接 Docker 引擎 | 启动 Docker Desktop，等待引擎就绪后重试 |
| MySQL 容器未运行 | 先 `docker compose -f docker-compose.prod.yml up -d` |
| mysqldump 退出码非 0 | 核对 .env 中 MYSQL_ROOT_PASSWORD 与数据库实际 root 密码；确认容器名与 -Project 一致 |
| 打包卷失败 | 检查 alpine 镜像拉取（首次需联网）、磁盘空间；确认卷名与 -Project 一致 |
| 备份目录建在未共享磁盘 | Docker Desktop → Settings → Resources → File sharing 添加该磁盘 |
| 备份目录权限不足 | 使用当前用户可写目录（如 D:\MathHubBackups），不要放在系统保护目录 |

### 10.7 PowerShell 禁止运行脚本

```powershell
# 仅对当前进程放宽（推荐，不修改系统策略）
Set-ExecutionPolicy -Scope Process Bypass

# 或以绕过方式运行单个脚本
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\backup.ps1
```

### 10.8 同时运行开发栈与生产栈

- 开发栈（`docker-compose.yml`）使用 3306、8000、5173、8080；生产栈只占用 8081，一般可以并存。
- 若开发栈也启用了 8081 或与其他服务冲突，修改 .env 的 WEB_PORT 并重建 web。
- 两套环境的数据卷与容器名不同，互不影响；不要对生产栈执行开发栈的初始化命令。

### 10.9 首次启动后端报数据库连接 / Flyway 失败

- 等 MySQL healthy 后再启动 backend（compose 已用 depends_on 控制；手动 `restart` 时注意顺序）。
- 如果曾经用旧密码初始化过 MySQL 卷，后续修改 .env 中的 DATABASE_PASSWORD 不会更新数据库用户密码；需要进 MySQL 用 ALTER USER 同步修改，或从备份恢复后重新按新密码部署。
- 不要用 `down -v` 来"修复"密码问题，除非确认可以清空数据。

### 10.10 登录后立刻掉线 / CSRF 校验失败

- 确认 SESSION_COOKIE_SECURE 与实际访问协议一致：HTTP 演示时必须为 false，HTTPS 部署时为 true。
- 浏览器开发者工具检查会话 Cookie 是否被保存、是否被清理策略拦截；确认访问地址始终是同一主机名与端口。
- 前后端同源（都经 8081）是正常部署形态，不需要额外 CORS 配置。

### 10.11 中文乱码

- 数据库使用 utf8mb4；脚本以 UTF-8 BOM 保存，并在脚本内设置 UTF-8 管道编码，正常不会乱码。
- 若从旧环境迁移，确认 mysqldump 与 mysql 客户端字符集为 utf8mb4；本仓库脚本默认使用 utf8mb4 数据。
- 浏览器页面乱码优先检查响应头 charset，Nginx 配置已设置 charset utf-8。

### 10.12 磁盘空间不足或日志过大

- `docker system df` 查看镜像/容器/卷/构建缓存占用；`docker system prune` 可清理未使用资源（不要加 -a 或 --volumes，以免误删有用数据）。
- 备份目录与 Docker 日志是常见增长源；按 8.3 的保留策略清理旧备份，按 9.1 设置日志轮转。
- 上传文件持续增长属于正常业务数据，不要直接把卷删掉；先备份再扩容或迁移。

### 10.13 时区不一致

数据库与容器统一使用 UTC；页面显示本地时间属于正常现象。排查问题时以日志时间与 UTC 对照，不要直接修改 MySQL 时区。

## 11. 与实施文档第 9 / 10 节的对应关系

### 11.1 第 9 节"安全、隐私与运维"

| 实施文档要求 | 本阶段覆盖情况 | 证据 / 操作入口 |
|---|---|---|
| HTTPS | 本机演示为 HTTP；公网部署建议前置反向代理并设置 SESSION_COOKIE_SECURE=true | 9.3 节；.env 的 SESSION_COOKIE_SECURE |
| 密码使用 BCrypt/Argon2 | 沿用既有 Spring Security 密码哈希实现，部署未改变；备份中的密码哈希恢复后仍可登录 | 8.4 节恢复后登录校验 |
| CSRF/CORS/XSS/SQL 注入防护 | 沿用既有后端安全配置；本阶段只增加同源 Nginx 反向代理，不新增跨域暴露面 | 第 1 节架构；第 4 节访问地址 |
| 上传限额、文件类型白名单、随机存储名、路径隔离 | 沿用既有实现；生产使用 mathhub-prod_uploads 持久化并纳入备份 | 8.1 节；第 3 节 UPLOAD_* 说明 |
| 按课程和资源可见性做服务端授权 | 沿用 Phase 2–7 的授权边界；AI 服务只接受内网调用并校验内部密钥 | 第 1 节架构；第 5 节端口暴露面 |
| 生产日志脱敏、设定保留期限 | Nginx 访问日志不含查询串与请求体；后端不输出密码/密钥；保留与轮转建议见 9.1 | frontend/nginx.conf；9.1 节 |
| 每日数据库备份，文件与索引一并备份或可重建，演练恢复 | backup.ps1 同时备份 MySQL、uploads、Chroma；restore.ps1 支持完整恢复与 -Force 安全阀；8.3 计划任务；8.4 恢复演练 | 8.1–8.6 节；manifest.json |
| Docker Compose 单机部署，公网前置反向代理，MySQL 不暴露公网，AI 仅内网 | compose 仅 web 发布 8081；MySQL/AI/backend 只在内部网络；公网建议见 9.3 | 第 1.1 节服务表；第 5 节端口核对 |
| 健康检查、磁盘/显存/任务失败监控 | MySQL healthcheck 与 backend /api/v1/health 可自动检查；磁盘用 docker system df，Ollama/GPU 用宿主任务管理器或 nvidia-smi 观察；任务失败在 backend/ai-service 日志中查看 | 第 4 节启动校验；第 6 节日志命令；10.3/10.12 |

### 11.2 第 10 节"非功能要求与验收"

| 实施文档要求 | 本阶段覆盖情况 | 证据 / 操作入口 |
|---|---|---|
| 常规接口 p95 < 1.5s，页面首屏 < 3s | 由收尾阶段性能基线与验收清单记录实测；本手册提供启动、日志与资源观测方法 | 第 6 节；收尾阶段验收清单（docs/Acceptance-Checklist.md） |
| 资源越权、未发布内容检索、教师跨课程写入必须被拒绝 | 沿用既有单元/集成测试与 Phase 6 检索过滤，部署不改变授权边界 | backend 测试；Phase 6 验收记录 |
| PDF/PPTX/DOCX 解析成功，引用页/幻灯片定位一致 | 沿用 Phase 5/6 实现；恢复后按 8.4 第 3 步重新提问验证引用 | 8.4 节恢复后校验 |
| 无相关知识时明确说明证据不足；引用必须对应真实片段 | 沿用 Phase 6 行为；恢复后提问可复核引用与源文件 | 8.4 节恢复后校验 |
| 上传失败、解析失败、模型不可用有可理解状态并可恢复 | 沿用既有页面状态；本手册 10.3、10.9、10.12 提供部署侧排障 | 第 10 节 |
| 核心流程覆盖单元/集成测试，端到端验收按角色旅程执行 | 既有后端测试与前端构建；完整 E2E 与验收由收尾阶段执行 | 收尾阶段验收清单 |
| 备份恢复后用户、资源元数据可用，向量索引可按资源重建 | backup.ps1 同时备份 uploads 与 Chroma，恢复后登录、资源、提问可验证；仅恢复 MySQL 时按资源发布流程重建索引 | 8.1、8.4、8.5 节 |

## 12. 答辩验收演示清单（约 10 分钟）

| 步骤 | 操作 | 预期结果 |
|---|---|---|
| 1 | `docker compose -f docker-compose.prod.yml ps` | 4 个容器 running，只有 web 暴露 8081 |
| 2 | 浏览器打开 http://localhost:8081，登录教师/学生账号 | 进入门户首页，角色菜单正确 |
| 3 | 教师上传一个 PDF/PPTX/DOCX 并发布 | 资源状态变为已发布，学生可见 |
| 4 | 学生向 AI 助手提问该资料内容 | 返回带文件名与页码/幻灯片引用的回答；无资料时明确说明证据不足 |
| 5 | 打开知识图谱页 | 节点、关系可浏览，详情与资源关联正常 |
| 6 | 运行 `.\scripts\backup.ps1` | 生成备份目录与 manifest.json，打印各文件大小 |
| 7 | 运行 `.\scripts\restore.ps1 -BackupPath <备份目录> -Force`，再重启 backend/ai-service | 恢复成功；重新登录后课程资源、聊天记录、图谱数据与备份时一致 |
| 8 | `docker compose -f docker-compose.prod.yml logs --tail=50 backend web` | 日志无密码、无内部密钥、无查询串 |
| 9 | 可选：停止 ai-service 后提问，再启动 | 前端给出模型不可用的可理解提示，恢复后提问正常 |

## 附录 A：关键命令速查

```powershell
# 构建与启动 / 停止 / 清库
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml down -v

# 状态与日志
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=200 backend
docker compose -f docker-compose.prod.yml logs -f --tail=200 ai-service

# 备份与恢复
.\scripts\backup.ps1
.\scripts\backup.ps1 -BackupRoot D:\MathHubBackups
.\scripts\restore.ps1 -BackupPath .\backups\20261106-103000 -Force
docker compose -f docker-compose.prod.yml restart backend ai-service

# Ollama（宿主）
ollama list
curl http://127.0.0.1:11434/api/tags
```

## 附录 B：manifest.json 结构示例

```json
{
  "schemaVersion": 1,
  "project": "mathhub-prod",
  "composeFile": "docker-compose.prod.yml",
  "createdAt": "2026-11-06T10:30:00.0000000+08:00",
  "createdAtUtc": "2026-11-06T02:30:00.0000000Z",
  "hostTimeZone": "China Standard Time",
  "git": { "commit": "<40 位提交号>", "branch": "master", "dirty": false },
  "containers": {
    "mathhub-prod-mysql-1": { "status": "running", "health": "healthy" },
    "mathhub-prod-ai-service-1": { "status": "running", "health": "healthy" },
    "mathhub-prod-backend-1": { "status": "running", "health": "healthy" },
    "mathhub-prod-web-1": { "status": "running", "health": "healthy" }
  },
  "volumes": {
    "mysqlData": "mathhub-prod_mysql-data",
    "aiData": "mathhub-prod_ai-data",
    "uploads": "mathhub-prod_uploads"
  },
  "database": { "name": "mathhub", "dumpFile": "mathhub.sql" },
  "files": {
    "mathhub.sql": { "bytes": 123456, "sha256": "<哈希>", "description": "MySQL 逻辑备份（库 mathhub）" },
    "uploads.tgz": { "bytes": 123456, "sha256": "<哈希>", "description": "上传文件卷 mathhub-prod_uploads" },
    "chroma.tgz": { "bytes": 123456, "sha256": "<哈希>", "description": "Chroma 向量卷 mathhub-prod_ai-data" }
  },
  "totalBytes": 370368,
  "restoreHint": ".\\scripts\\restore.ps1 -BackupPath \"<备份目录>\" -Force"
}
```

## 附录 C：相关文件

| 文件 | 用途 |
|---|---|
| docker-compose.prod.yml | 生产 Compose 定义（容器、卷、端口、环境变量） |
| frontend/nginx.conf | Nginx 静态资源与 /api 反向代理配置 |
| backend/Dockerfile、frontend/Dockerfile、ai-service/Dockerfile | 各服务镜像构建 |
| scripts/backup.ps1 | 备份 MySQL、uploads、Chroma 并生成 manifest |
| scripts/restore.ps1 | 按 manifest 校验并恢复数据 |
| scripts/daily-backup.ps1 | 计划任务入口：备份 + 清理 + 日志 |
| scripts/prune-backups.ps1 | 预演/执行过期备份清理 |
| scripts/register-backup-task.ps1 | 注册或注销每日备份计划任务 |
| scripts/load-test.mjs | 零依赖并发压测，输出 p50/p95/p99 |
| scripts/health-watch.ps1 | 最低监控探针：健康、磁盘、容器、证书，可选 Webhook 告警 |
| docs/examples/nginx-https.conf.example | 宿主机 HTTPS 反向代理示例 |
| docs/Deployment-Window-B5.md | B5 部署窗口操作清单（决策门、停机步骤、回滚与验收表） |
| .env.example | 环境变量示例（复制为 .env 后修改） |
| docs/MathHub-实施文档.md | 产品与技术实施文档（第 9/10 节为本手册依据） |