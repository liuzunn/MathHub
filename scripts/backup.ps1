<#
.SYNOPSIS
    MathHub 生产栈备份脚本：MySQL 逻辑备份 + 上传文件卷 + Chroma 向量卷。
.DESCRIPTION
    在仓库根目录执行（Windows PowerShell 5.1 或 PowerShell 7）：
        .\scripts\backup.ps1
        .\scripts\backup.ps1 -BackupRoot D:\MathHubBackups

    默认写入 <仓库根>\backups\<yyyyMMdd-HHmmss>\，包含：
        mathhub.sql   MySQL 逻辑备份（库 mathhub）
        uploads.tgz   卷 <Project>_uploads 的打包
        chroma.tgz    卷 <Project>_ai-data 的打包
        manifest.json 备份时间、容器状态、文件大小与 SHA256、Git 提交

    任一环节失败都会 Write-Error 并以退出码 1 结束。脚本只读容器与源卷，不修改生产数据。
.PARAMETER BackupRoot
    备份根目录，默认 <仓库根>\backups；相对路径按仓库根解析。
.PARAMETER Project
    Compose 项目名（docker-compose.prod.yml 顶层 name），默认 mathhub-prod。
    容器名：由 Compose 项目名 + 服务名动态解析（如 mathhub-prod-mysql-1），不再依赖固定 container_name。
    卷名：<Project>_mysql-data、<Project>_ai-data、<Project>_uploads。
.EXAMPLE
    .\scripts\backup.ps1
.EXAMPLE
    .\scripts\backup.ps1 -BackupRoot D:\MathHubBackups -Project mathhub-prod
#>
[CmdletBinding()]
param(
    [string]$BackupRoot = "",
    [string]$Project = "mathhub-prod"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# 统一使用 UTF-8：读取 docker 输出（mysqldump 输出 UTF-8）时中文不乱码，
# 写入 mathhub.sql 与 manifest.json 时为无 BOM 的 UTF-8。
$script:Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = $script:Utf8NoBom
try { [Console]::OutputEncoding = $script:Utf8NoBom } catch { }

$script:RepoRoot = Split-Path -Parent $PSScriptRoot
$script:BackupDir = $null

# 未预期错误（例如磁盘写入失败）时同样保证退出码非 0，并清理半成品备份目录。
trap {
    Write-Error -Message ("备份未完成：" + $_.Exception.Message) -ErrorAction Continue
    if ($null -ne $script:BackupDir -and (Test-Path -LiteralPath $script:BackupDir)) {
        Remove-Item -LiteralPath $script:BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    exit 1
}

function Write-Step {
    param([string]$Message)
    Write-Host "[备份] $Message" -ForegroundColor Cyan
}

function Fail {
    param([string]$Message)
    Write-Error -Message $Message -ErrorAction Continue
    # 失败时删除半成品备份目录，避免把残缺备份误当成可用备份
    if ($null -ne $script:BackupDir -and (Test-Path -LiteralPath $script:BackupDir)) {
        Remove-Item -LiteralPath $script:BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    }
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
    # 这里临时降级错误处理并丢弃 stderr（例如 mysqldump 的“命令行密码不安全”警告），
    # 由调用方检查 $LASTEXITCODE 判断成败。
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

function Export-MySqlDump {
    # 逐行把 mysqldump 输出写入 UTF-8 无 BOM 文件，避免 Out-File 在 PowerShell 5.1 中写入 BOM。
    param(
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$DestinationPath
    )
    $writer = [System.IO.StreamWriter]::new($DestinationPath, $false, $script:Utf8NoBom)
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "SilentlyContinue"
        $writer.NewLine = [string][char]10
        & docker @Arguments 2>$null | ForEach-Object { $writer.WriteLine($_) }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
        $writer.Dispose()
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
    # 返回 "status|health"，例如 "running|healthy"；容器不存在时返回 "missing|none"。
    param([Parameter(Mandatory = $true)][string]$Name)
    $format = "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"
    $output = Invoke-QuietCommand -FilePath "docker" -Arguments @("inspect", "--format", $format, $Name)
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(([string]$output))) {
        return "missing|none"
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

function Assert-VolumeExists {
    param([Parameter(Mandatory = $true)][string]$VolumeName)
    $null = Invoke-QuietCommand -FilePath "docker" -Arguments @("volume", "inspect", $VolumeName)
    if ($LASTEXITCODE -ne 0) {
        Fail "找不到 Docker 卷 $VolumeName。请先执行 docker compose -f docker-compose.prod.yml up -d，并确认 -Project 参数与 compose 顶层 name 一致。"
    }
}

function Export-VolumeArchive {
    # 用 alpine 容器把命名卷打包到备份目录，源卷以只读方式挂载。
    param(
        [Parameter(Mandatory = $true)][string]$VolumeName,
        [Parameter(Mandatory = $true)][string]$ArchiveFileName,
        [Parameter(Mandatory = $true)][string]$DestinationDirectory
    )
    $archivePath = Join-Path $DestinationDirectory $ArchiveFileName
    $tarCommand = "tar czf /backup/$ArchiveFileName -C /data ."
    $volumeMount = $VolumeName + ":/data:ro"
    $backupMount = $DestinationDirectory + ":/backup"
    $tarArguments = @("run", "--rm", "-v", $volumeMount, "-v", $backupMount, "alpine", "sh", "-c", $tarCommand)
    $null = Invoke-QuietCommand -FilePath "docker" -Arguments $tarArguments
    if ($LASTEXITCODE -ne 0) {
        Fail "打包卷 $VolumeName 失败（退出码 $LASTEXITCODE）。请确认 alpine 镜像可用（首次运行需联网拉取），并检查磁盘空间。"
    }
    if (-not (Test-Path -LiteralPath $archivePath -PathType Leaf)) {
        Fail "打包卷 $VolumeName 后未找到文件 $ArchiveFileName。"
    }
    $length = (Get-Item -LiteralPath $archivePath).Length
    if ($length -le 0) {
        Fail "打包卷 $VolumeName 得到的 $ArchiveFileName 是空文件。"
    }
    return $length
}

function Get-FileEntry {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Description
    )
    $item = Get-Item -LiteralPath $Path
    $hash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    return [ordered]@{
        bytes       = $item.Length
        sha256      = $hash
        description = $Description
    }
}

# ---------------------------------------------------------------------------
# 主流程：先做只读检查，全部通过后才创建备份目录并写入数据
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "MathHub 生产备份" -ForegroundColor White
Write-Host "  仓库根目录 : $script:RepoRoot"
Write-Host "  Compose 项目: $Project"
Write-Host ""

if ([string]::IsNullOrWhiteSpace($Project)) {
    Fail "-Project 不能为空。默认值应为 mathhub-prod。"
}

Assert-DockerEngine

$mysqlContainer = Resolve-ComposeContainerId -Project $Project -Service "mysql"
$mysqlState = Get-ContainerState -Name $mysqlContainer
if (-not $mysqlState.StartsWith("running")) {
    Fail "MySQL 容器 $mysqlContainer 未运行（当前状态：$mysqlState）。请先执行 docker compose -f docker-compose.prod.yml up -d。"
}

$uploadsVolume = $Project + "_uploads"
$aiDataVolume = $Project + "_ai-data"
Assert-VolumeExists -VolumeName $uploadsVolume
Assert-VolumeExists -VolumeName $aiDataVolume

$dotEnvPath = Join-Path $script:RepoRoot ".env"
$rootPassword = Get-RequiredSecret -Name "MYSQL_ROOT_PASSWORD" -DotEnvPath $dotEnvPath

# manifest 中记录四个容器的状态（Compose 项目名 + 服务；兼容无固定 container_name 的配置）
$containerStates = [ordered]@{}
foreach ($service in @("mysql", "ai-service", "backend", "web")) {
    $containerId = Resolve-ComposeContainerId -Project $Project -Service $service
    $containerName = (Invoke-QuietCommand -FilePath "docker" -Arguments @("inspect", "--format", "{{.Name}}", $containerId))
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(([string]$containerName))) {
        $containerName = "$Project-$service-1"
    } else {
        $containerName = ([string]$containerName).Trim().TrimStart("/")
    }
    $rawState = Get-ContainerState -Name $containerId
    $parts = $rawState.Split("|")
    $health = "none"
    if ($parts.Count -gt 1) {
        $health = $parts[1]
    }
    $containerStates[$containerName] = [ordered]@{
        status = $parts[0]
        health = $health
    }
}

# 首次备份时需要拉取 alpine 镜像，提前给出提示，避免看起来像卡住
$null = Invoke-QuietCommand -FilePath "docker" -Arguments @("image", "inspect", "alpine")
if ($LASTEXITCODE -ne 0) {
    Write-Host "[提示] 本地没有 alpine 镜像，打包时将自动拉取（首次备份需要联网）。" -ForegroundColor Yellow
}

# 计算并创建本次备份目录
if ([string]::IsNullOrWhiteSpace($BackupRoot)) {
    $backupRootPath = Join-Path $script:RepoRoot "backups"
} elseif ([System.IO.Path]::IsPathRooted($BackupRoot)) {
    $backupRootPath = $BackupRoot
} else {
    $backupRootPath = Join-Path $script:RepoRoot $BackupRoot
}
if (-not (Test-Path -LiteralPath $backupRootPath)) {
    New-Item -ItemType Directory -Path $backupRootPath -Force | Out-Null
}
$backupRootPath = (Resolve-Path -LiteralPath $backupRootPath).Path
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$destination = Join-Path $backupRootPath $stamp
$suffix = 1
while (Test-Path -LiteralPath $destination) {
    $suffix = $suffix + 1
    $destination = Join-Path $backupRootPath ($stamp + "-" + $suffix)
}
New-Item -ItemType Directory -Path $destination -Force | Out-Null
$script:BackupDir = (Resolve-Path -LiteralPath $destination).Path
$destination = $script:BackupDir

# 1) MySQL 逻辑备份
Write-Step "导出 MySQL（容器 $mysqlContainer，库 mathhub）"
$dumpPath = Join-Path $destination "mathhub.sql"
$dumpArguments = @(
    "exec", "-i", $mysqlContainer,
    "mysqldump", "-u", "root", "-p$rootPassword",
    "--single-transaction", "--routines", "--triggers",
    "--databases", "mathhub"
)
# 密码紧贴 -p，不能有空格；stderr 只包含“命令行密码不安全”的警告，因此丢弃。
# 以 UTF-8 无 BOM 逐行写入，保证恢复时 Get-Content -Raw 读到的中文与 MySQL 一致。
$dumpExitCode = Export-MySqlDump -Arguments $dumpArguments -DestinationPath $dumpPath
if ($dumpExitCode -ne 0) {
    Fail "mysqldump 失败（退出码 $dumpExitCode）。请确认容器 $mysqlContainer 正常运行，且 .env 或环境变量中的 MYSQL_ROOT_PASSWORD 与该容器初始化时一致。"
}
if (-not (Test-Path -LiteralPath $dumpPath -PathType Leaf)) {
    Fail "mysqldump 未生成文件 $dumpPath。"
}
$dumpSize = (Get-Item -LiteralPath $dumpPath).Length
if ($dumpSize -le 0) {
    Fail "mysqldump 输出为空，数据库可能不可用，或密码错误。"
}

# 2) 两个数据卷打包
Write-Step "打包上传文件卷 $uploadsVolume"
$null = Export-VolumeArchive -VolumeName $uploadsVolume -ArchiveFileName "uploads.tgz" -DestinationDirectory $destination
Write-Step "打包 Chroma 向量卷 $aiDataVolume"
$null = Export-VolumeArchive -VolumeName $aiDataVolume -ArchiveFileName "chroma.tgz" -DestinationDirectory $destination

# 3) 记录 Git 版本（仓库不是 Git 仓库或未安装 Git 时不影响备份）
Write-Step "记录 Git 版本与备份清单"
$gitCommit = "unknown"
$gitBranch = "unknown"
$gitDirty = $false
$gitExecutable = Get-Command git -ErrorAction SilentlyContinue
if ($null -ne $gitExecutable) {
    $commitOutput = Invoke-QuietCommand -FilePath "git" -Arguments @("-C", $script:RepoRoot, "rev-parse", "HEAD")
    if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace(([string]$commitOutput))) {
        $gitCommit = ([string]$commitOutput).Trim()
    }
    $branchOutput = Invoke-QuietCommand -FilePath "git" -Arguments @("-C", $script:RepoRoot, "rev-parse", "--abbrev-ref", "HEAD")
    if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace(([string]$branchOutput))) {
        $gitBranch = ([string]$branchOutput).Trim()
    }
    $statusOutput = Invoke-QuietCommand -FilePath "git" -Arguments @("-C", $script:RepoRoot, "status", "--porcelain")
    if ($LASTEXITCODE -eq 0) {
        $gitDirty = (@($statusOutput).Count -gt 0)
    }
}

# 4) 生成 manifest.json
$sqlEntry = Get-FileEntry -Path $dumpPath -Description "MySQL 逻辑备份（库 mathhub）"
$uploadsEntry = Get-FileEntry -Path (Join-Path $destination "uploads.tgz") -Description "上传文件卷 $uploadsVolume"
$chromaEntry = Get-FileEntry -Path (Join-Path $destination "chroma.tgz") -Description "Chroma 向量卷 $aiDataVolume"
$fileEntries = [ordered]@{
    "mathhub.sql" = $sqlEntry
    "uploads.tgz" = $uploadsEntry
    "chroma.tgz"  = $chromaEntry
}
$totalBytes = [int64]0
foreach ($entryName in $fileEntries.Keys) {
    $totalBytes = $totalBytes + [int64]$fileEntries[$entryName].bytes
}

$manifest = [ordered]@{
    schemaVersion = 1
    project       = $Project
    composeFile   = "docker-compose.prod.yml"
    createdAt     = (Get-Date).ToString("o")
    createdAtUtc  = (Get-Date).ToUniversalTime().ToString("o")
    hostTimeZone  = (Get-TimeZone).Id
    git           = [ordered]@{
        commit = $gitCommit
        branch = $gitBranch
        dirty  = $gitDirty
    }
    containers    = $containerStates
    volumes       = [ordered]@{
        mysqlData = $Project + "_mysql-data"
        aiData    = $aiDataVolume
        uploads   = $uploadsVolume
    }
    database      = [ordered]@{
        name        = "mathhub"
        dumpFile    = "mathhub.sql"
        dumpOptions = @("--single-transaction", "--routines", "--triggers", "--databases mathhub")
    }
    files         = $fileEntries
    totalBytes    = $totalBytes
    restoreHint   = '.\scripts\restore.ps1 -BackupPath "' + $destination + '" -Force'
}
$manifestPath = Join-Path $destination "manifest.json"
$manifestJson = $manifest | ConvertTo-Json -Depth 8
[System.IO.File]::WriteAllText($manifestPath, $manifestJson + [Environment]::NewLine, $script:Utf8NoBom)
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    Fail "写入 manifest.json 失败：$manifestPath"
}

# 5) 输出摘要与恢复提示
Write-Host ""
Write-Host "备份完成：$destination" -ForegroundColor Green
$containerSummary = ($containerStates.Keys | ForEach-Object { "$_=" + $containerStates[$_].status }) -join ", "
Write-Host "  容器状态：$containerSummary"
foreach ($entryName in $fileEntries.Keys) {
    $sizeMb = [math]::Round(([double]$fileEntries[$entryName].bytes) / 1MB, 2)
    Write-Host ("  {0,-14} {1,10:N2} MB  {2}" -f $entryName, $sizeMb, $fileEntries[$entryName].description)
}
Write-Host ("  {0,-14} {1,10:N2} MB" -f "合计", ([math]::Round([double]$totalBytes / 1MB, 2)))
Write-Host ""
Write-Host "恢复命令：" -ForegroundColor Yellow
Write-Host ('  .\scripts\restore.ps1 -BackupPath "' + $destination + '" -Force')
Write-Host "恢复后请重启应用容器："
Write-Host "  docker compose -f docker-compose.prod.yml restart backend ai-service"
Write-Host ""
