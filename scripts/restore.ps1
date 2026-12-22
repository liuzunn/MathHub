<#
.SYNOPSIS
    MathHub 生产栈恢复脚本：用 backup.ps1 的产物覆盖 MySQL、上传文件卷与 Chroma 向量卷。
.DESCRIPTION
    恢复会覆盖当前数据，必须显式传入 -Force 才会执行。典型用法（在仓库根目录）：
        .\scripts\restore.ps1 -BackupPath .\backups\20261106-103000 -Force

    恢复顺序：先恢复两个卷（uploads、ai-data），再导入 mathhub.sql。
    结束后按提示重启 backend 与 ai-service，并按输出中的清单做恢复后校验。
    任一环节失败都会 Write-Error 并以退出码 1 结束。
.PARAMETER BackupPath
    backup.ps1 生成的备份目录，须包含 mathhub.sql、uploads.tgz、chroma.tgz、manifest.json。
.PARAMETER Project
    Compose 项目名（docker-compose.prod.yml 顶层 name），默认 mathhub-prod。
.PARAMETER Force
    显式确认覆盖现有数据；缺少该开关时脚本拒绝执行。
.EXAMPLE
    .\scripts\restore.ps1 -BackupPath .\backups\20261106-103000 -Force
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$BackupPath,
    [string]$Project = "mathhub-prod",
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# 统一使用 UTF-8：读取备份文件与 docker 输出时中文不乱码，写入 docker stdin 时也按 UTF-8。
$script:Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = $script:Utf8NoBom
try { [Console]::OutputEncoding = $script:Utf8NoBom } catch { }

$script:RepoRoot = Split-Path -Parent $PSScriptRoot

# 未预期错误时同样保证退出码非 0。
trap {
    Write-Error -Message ("恢复未完成：" + $_.Exception.Message) -ErrorAction Continue
    exit 1
}

function Write-Step {
    param([string]$Message)
    Write-Host "[恢复] $Message" -ForegroundColor Cyan
}

function Fail {
    param([string]$Message)
    Write-Error -Message $Message -ErrorAction Continue
    exit 1
}

function Get-DotEnvValue {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Key
    )
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $null
    }
    $pattern = "^\s*(?:export\s+)?" + [System.Text.RegularExpressions.Regex]::Escape($Key) + "\s*=\s*(.*)$"
    foreach ($line in Get-Content -LiteralPath $Path -Encoding UTF8) {
        if ($line -match $pattern) {
            $value = $Matches[1].Trim()
            if ($value.Length -ge 2) {
                $first = $value.Substring(0, 1)
                $last = $value.Substring($value.Length - 1, 1)
                if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
                    $value = $value.Substring(1, $value.Length - 2)
                }
            }
            return $value
        }
    }
    return $null
}

function Get-RequiredSecret {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$DotEnvPath
    )
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrWhiteSpace($value)) {
        $value = Get-DotEnvValue -Path $DotEnvPath -Key $Name
    }
    if ([string]::IsNullOrWhiteSpace($value)) {
        Fail "缺少必需的环境变量 $Name：请先在当前 PowerShell 设置，或在仓库根 .env 中配置（参考 .env.example）。"
    }
    return $value.Trim()
}

function Invoke-QuietCommand {
    # Windows PowerShell 5.1 在 $ErrorActionPreference = Stop 时，原生命令写 stderr 会被当成终止错误。
    # 这里临时降级错误处理并丢弃 stderr（例如 docker 的提示信息），由调用方检查 $LASTEXITCODE。
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    try {
        & $FilePath @Arguments 2>$null
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Assert-DockerEngine {
    $dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
    if ($null -eq $dockerCommand) {
        Fail "未找到 docker 命令。请确认已安装 Docker Desktop，并在新的终端中重试。"
    }
    $serverVersion = Invoke-QuietCommand -FilePath "docker" -Arguments @("version", "--format", "{{.Server.Version}}")
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(([string]$serverVersion))) {
        Fail "无法连接 Docker 引擎。请先启动 Docker Desktop，确认 docker 命令可用后重试。"
    }
}

function Get-ContainerState {
    param([Parameter(Mandatory = $true)][string]$Name)
    $format = "{{.State.Status}}"
    $output = Invoke-QuietCommand -FilePath "docker" -Arguments @("inspect", "--format", $format, $Name)
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(([string]$output))) {
        return "missing"
    }
    return ([string]$output).Trim()
}

function Resolve-ComposeContainerId {
    # Compose no longer pins container_name: resolve the service container by labels,
    # falling back to the standard <project>-<service>-1 name for older Compose versions.
    param([Parameter(Mandatory = $true)][string]$Project, [Parameter(Mandatory = $true)][string]$Service)
    $output = Invoke-QuietCommand -FilePath "docker" -Arguments @(
        "ps", "--filter", "label=com.docker.compose.project=$Project",
        "--filter", "label=com.docker.compose.service=$Service", "--format", "{{.ID}}")
    if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace(([string]$output))) {
        return (([string]$output) -split "`n")[0].Trim()
    }
    return "$Project-$Service-1"
}

function Assert-VolumeExistsOrCreate {
    # 换机恢复时卷可能尚不存在：此时创建同名空卷，确保恢复到与 compose 一致的名字。
    param([Parameter(Mandatory = $true)][string]$VolumeName)
    $null = Invoke-QuietCommand -FilePath "docker" -Arguments @("volume", "inspect", $VolumeName)
    if ($LASTEXITCODE -eq 0) {
        return
    }
    $null = Invoke-QuietCommand -FilePath "docker" -Arguments @("volume", "create", $VolumeName)
    if ($LASTEXITCODE -ne 0) {
        Fail "无法创建 Docker 卷 $VolumeName。请确认 Docker 引擎工作正常。"
    }
    Write-Host "[提示] 卷 $VolumeName 不存在，已创建空卷并准备恢复。" -ForegroundColor Yellow
}

function Get-ManifestProperty {
    # 安全读取 manifest.json 的字段：文件缺失或格式变化时返回 $null，而不是直接报错。
    param($Object, [string]$Name)
    if ($null -eq $Object) {
        return $null
    }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) {
        return $null
    }
    return $property.Value
}

function Restore-VolumeArchive {
    param(
        [Parameter(Mandatory = $true)][string]$VolumeName,
        [Parameter(Mandatory = $true)][string]$ArchivePath
    )
    $archiveFile = Split-Path -Leaf $ArchivePath
    $mountDirectory = Split-Path -Parent $ArchivePath
    $shellCommand = "rm -rf /data/* && tar xzf /backup/$archiveFile -C /data"
    $volumeMount = $VolumeName + ":/data"
    $backupMount = $mountDirectory + ":/backup:ro"
    $runArguments = @("run", "--rm", "-v", $volumeMount, "-v", $backupMount, "alpine", "sh", "-c", $shellCommand)
    $null = Invoke-QuietCommand -FilePath "docker" -Arguments $runArguments
    if ($LASTEXITCODE -ne 0) {
        Fail "恢复卷 $VolumeName 失败（退出码 $LASTEXITCODE）。请确认 alpine 镜像可用（首次运行需联网拉取）且备份文件未损坏。"
    }
}

# ---------------------------------------------------------------------------
# 1) 参数与备份目录校验（只读检查，不触碰生产数据）
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "MathHub 生产恢复" -ForegroundColor White
Write-Host "  仓库根目录 : $script:RepoRoot"
Write-Host "  Compose 项目: $Project"
Write-Host "  备份目录    : $BackupPath"
Write-Host ""

if (-not $Force) {
    Fail "恢复会覆盖当前数据库、上传文件和向量索引，必须显式传入 -Force 确认。示例：.\scripts\restore.ps1 -BackupPath .\backups\20261106-103000 -Force"
}
if ([string]::IsNullOrWhiteSpace($Project)) {
    Fail "-Project 不能为空。默认值应为 mathhub-prod。"
}
if (-not (Test-Path -LiteralPath $BackupPath)) {
    Fail "备份目录不存在：$BackupPath"
}
$backupDirectory = (Resolve-Path -LiteralPath $BackupPath).Path
if (-not (Test-Path -LiteralPath $backupDirectory -PathType Container)) {
    Fail "BackupPath 必须指向备份目录：$backupDirectory"
}

$requiredFileNames = @("mathhub.sql", "uploads.tgz", "chroma.tgz", "manifest.json")
foreach ($fileName in $requiredFileNames) {
    $filePath = Join-Path $backupDirectory $fileName
    if (-not (Test-Path -LiteralPath $filePath -PathType Leaf)) {
        Fail "备份不完整：缺少 $fileName（目录 $backupDirectory）。请使用 backup.ps1 完整生成的备份目录。"
    }
    if ((Get-Item -LiteralPath $filePath).Length -le 0) {
        Fail "备份文件为空：$filePath"
    }
}

$manifest = $null
try {
    $manifestRaw = Get-Content -LiteralPath (Join-Path $backupDirectory "manifest.json") -Raw -Encoding UTF8
    $manifest = $manifestRaw | ConvertFrom-Json
} catch {
    Fail "manifest.json 无法解析，备份可能已损坏：$($_.Exception.Message)"
}
if ($null -eq $manifest) {
    Fail "manifest.json 内容为空：$(Join-Path $backupDirectory 'manifest.json')"
}

$manifestProject = Get-ManifestProperty -Object $manifest -Name "project"
$manifestCreatedAt = Get-ManifestProperty -Object $manifest -Name "createdAt"
$manifestGit = Get-ManifestProperty -Object $manifest -Name "git"
$manifestCommit = Get-ManifestProperty -Object $manifestGit -Name "commit"
Write-Step "备份目录：$backupDirectory"
Write-Host "  备份时间：$manifestCreatedAt"
Write-Host "  备份项目：$manifestProject"
Write-Host "  Git 提交：$manifestCommit"
if ($null -ne $manifestProject -and ([string]$manifestProject) -ne $Project) {
    Write-Warning "备份记录的 Compose 项目是 $manifestProject，与本次 -Project $Project 不一致；请确认容器与卷名匹配后再继续。"
}

# 用 manifest 记录的字节数做完整性校验，避免恢复被截断的备份
$manifestFiles = Get-ManifestProperty -Object $manifest -Name "files"
foreach ($fileName in @("mathhub.sql", "uploads.tgz", "chroma.tgz")) {
    $entry = Get-ManifestProperty -Object $manifestFiles -Name $fileName
    $expectedBytes = Get-ManifestProperty -Object $entry -Name "bytes"
    if ($null -eq $expectedBytes) {
        continue
    }
    $actualBytes = (Get-Item -LiteralPath (Join-Path $backupDirectory $fileName)).Length
    if ([int64]$actualBytes -ne [int64]$expectedBytes) {
        Fail "$fileName 实际大小（$actualBytes 字节）与 manifest 记录（$expectedBytes 字节）不一致，备份可能已损坏或被截断。"
    }
}

# ---------------------------------------------------------------------------
# 2) 环境检查：Docker、卷、MySQL 容器
# ---------------------------------------------------------------------------
Assert-DockerEngine

$mysqlContainer = Resolve-ComposeContainerId -Project $Project -Service "mysql"
$mysqlState = Get-ContainerState -Name $mysqlContainer
if (-not $mysqlState.StartsWith("running")) {
    Fail "MySQL 容器 $mysqlContainer 未运行（当前状态：$mysqlState）。请先执行 docker compose -f docker-compose.prod.yml up -d mysql，再重新运行恢复。"
}

$backendState = Get-ContainerState -Name (Resolve-ComposeContainerId -Project $Project -Service "backend")
$aiState = Get-ContainerState -Name (Resolve-ComposeContainerId -Project $Project -Service "ai-service")
if ($backendState -eq "running" -or $aiState -eq "running") {
    Write-Host ""
    Write-Host "[警告] 检测到应用容器仍在运行（backend=$backendState，ai-service=$aiState）。" -ForegroundColor Yellow
    Write-Host "       建议先停止应用容器再恢复卷，避免恢复过程中写入旧数据：" -ForegroundColor Yellow
    Write-Host "       docker compose -f docker-compose.prod.yml stop backend ai-service"
    Write-Host "       本脚本将继续执行，完成后请重启应用容器。" -ForegroundColor Yellow
    Write-Host ""
}

$dotEnvPath = Join-Path $script:RepoRoot ".env"
$rootPassword = Get-RequiredSecret -Name "MYSQL_ROOT_PASSWORD" -DotEnvPath $dotEnvPath

$uploadsVolume = $Project + "_uploads"
$aiDataVolume = $Project + "_ai-data"
Assert-VolumeExistsOrCreate -VolumeName $uploadsVolume
Assert-VolumeExistsOrCreate -VolumeName $aiDataVolume

# ---------------------------------------------------------------------------
# 3) 恢复两个卷，再导入 MySQL
# ---------------------------------------------------------------------------
Write-Host "[恢复] 即将用以下备份覆盖现有数据（-Force 已确认）：" -ForegroundColor Yellow
Write-Host "  卷 $uploadsVolume <- uploads.tgz"
Write-Host "  卷 $aiDataVolume <- chroma.tgz"
Write-Host "  库 mathhub @ $mysqlContainer <- mathhub.sql"
Write-Host ""

Write-Step "恢复上传文件卷 $uploadsVolume"
Restore-VolumeArchive -VolumeName $uploadsVolume -ArchivePath (Join-Path $backupDirectory "uploads.tgz")
Write-Step "恢复 Chroma 向量卷 $aiDataVolume"
Restore-VolumeArchive -VolumeName $aiDataVolume -ArchivePath (Join-Path $backupDirectory "chroma.tgz")

Write-Step "导入 MySQL（容器 $mysqlContainer，库 mathhub）"
$sqlPath = Join-Path $backupDirectory "mathhub.sql"
$sqlContent = Get-Content -LiteralPath $sqlPath -Raw -Encoding UTF8
$previousPreference = $ErrorActionPreference
$ErrorActionPreference = "SilentlyContinue"
try {
    $sqlContent | & docker exec -i $mysqlContainer mysql -u root "-p$rootPassword" 2>$null
    $importExitCode = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previousPreference
}
if ($importExitCode -ne 0) {
    Fail "导入 MySQL 失败（退出码 $importExitCode）。数据库可能处于部分恢复状态，请检查容器日志后重新执行恢复。"
}

# ---------------------------------------------------------------------------
# 4) 完成提示与恢复后校验清单
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "恢复完成：$backupDirectory" -ForegroundColor Green
Write-Host ""
Write-Host "请重启应用容器，使恢复后的数据库、上传文件与向量索引生效：" -ForegroundColor Yellow
Write-Host "  docker compose -f docker-compose.prod.yml restart backend ai-service"
Write-Host "如果恢复前手动停止过服务，请改用："
Write-Host "  docker compose -f docker-compose.prod.yml up -d backend ai-service"
Write-Host ""
Write-Host "恢复后校验清单："
Write-Host "  1. 浏览器访问 http://localhost:8081，用已知账号登录"
Write-Host "  2. 打开课程资源，确认文件可下载/预览"
Write-Host "  3. 在 AI 助手中提问，确认返回带引用的回答（验证 Chroma 与 Ollama 可用）"
Write-Host "  4. 打开知识图谱页，确认节点/关系与备份时一致"
Write-Host "  5. 查看日志确认无异常：docker compose -f docker-compose.prod.yml logs --tail=100 backend ai-service"
Write-Host ""
