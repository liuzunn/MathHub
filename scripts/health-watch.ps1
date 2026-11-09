<#
.SYNOPSIS
    MathHub 最低监控探针：健康检查、磁盘余量、容器异常、证书到期，可选出站 Webhook 告警。

.DESCRIPTION
    一次运行完成四项检查，任一失败即以退出码 1 结束，便于计划任务或外部监控按退出码判警。
    设计为无第三方依赖：只用 PowerShell 内建 cmdlet 与 docker CLI；证书检查用 .NET SslStream。

    典型用法：
        .\scripts\health-watch.ps1 -DiskDrive D -Domain mathhub.example.edu.cn `
            -WebhookUrl https://example.invalid/hook -LogPath D:\MathHubBackups\health-watch.log

    告警自测（不依赖真实故障）：
        .\scripts\health-watch.ps1 -ForceFail -WebhookUrl http://127.0.0.1:9099/alert

.PARAMETER BaseUrl
    站点根地址。HTTPS 入口启用后改为 https://<域名>。

.PARAMETER ContainerPrefix
    容器名前缀，用于筛选本项目的容器（默认 mathhub-prod）。

.PARAMETER DiskDrive
    需要检查余量的盘符，默认 D。

.PARAMETER Domain
    可选。填写后检查 443 证书剩余天数；留空则跳过证书检查（HTTP 演示阶段）。

.PARAMETER WebhookUrl
    可选。有失败项时向该地址 POST JSON；便于对接企业微信/钉钉/自建告警。

.PARAMETER ForceFail
    强制注入一条失败项，用于验证告警链路是否可达。

.EXAMPLE
    .\scripts\health-watch.ps1
    .\scripts\health-watch.ps1 -BaseUrl https://mathhub.example.edu.cn -Domain mathhub.example.edu.cn -WebhookUrl https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=***
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = "http://127.0.0.1:8081",
    [string]$HealthPath = "/api/v1/health",
    [string]$ContainerPrefix = "mathhub-prod",
    [string]$DiskDrive = "D",
    [int]$DiskFreeThresholdPercent = 15,
    [string]$Domain = "",
    [int]$CertMinDays = 14,
    [string]$WebhookUrl = "",
    [string]$LogPath = "",
    [int]$TimeoutSeconds = 10,
    [switch]$ForceFail
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$script:results = New-Object System.Collections.ArrayList

function Add-Result {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][bool]$Ok,
        [Parameter(Mandatory = $true)][string]$Detail
    )
    $null = $script:results.Add([pscustomobject]@{ Name = $Name; Ok = $Ok; Detail = $Detail })
}

function Test-Health {
    $url = ($BaseUrl.TrimEnd("/")) + $HealthPath
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $TimeoutSeconds
        $body = [string]$response.Content
        if ($response.StatusCode -ne 200) {
            Add-Result -Name "health" -Ok $false -Detail "HTTP $($response.StatusCode) ($url)"
            return
        }
        if ($body -notmatch '"status"\s*:\s*"ok"') {
            Add-Result -Name "health" -Ok $false -Detail "200 但响应不是 ok：$($body.Substring(0, [Math]::Min(80, $body.Length)))"
            return
        }
        Add-Result -Name "health" -Ok $true -Detail "200 $url"
    } catch {
        Add-Result -Name "health" -Ok $false -Detail "请求失败：$($_.Exception.Message)"
    }
}

function Test-Disk {
    try {
        $drive = Get-PSDrive -Name $DiskDrive -ErrorAction Stop
        $free = [double]$drive.Free
        $used = [double]$drive.Used
        $total = $free + $used
        if ($total -le 0) {
            Add-Result -Name "disk" -Ok $false -Detail "无法读取 $DiskDrive 容量"
            return
        }
        $percent = [Math]::Round(($free / $total) * 100, 1)
        $ok = $percent -ge $DiskFreeThresholdPercent
        Add-Result -Name "disk" -Ok $ok -Detail "$DiskDrive 剩余 $percent%（阈值 $DiskFreeThresholdPercent%，可用 $([Math]::Round($free/1GB,1)) GB）"
    } catch {
        Add-Result -Name "disk" -Ok $false -Detail "读取 $DiskDrive 失败：$($_.Exception.Message)"
    }
}

function Test-Containers {
    $docker = Get-Command docker -ErrorAction SilentlyContinue
    if ($null -eq $docker) {
        Add-Result -Name "containers" -Ok $false -Detail "未找到 docker 命令"
        return
    }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    try {
        $lines = & docker ps -a --filter "name=$ContainerPrefix" --format "{{.Names}}|{{.State}}|{{.Status}}" 2>$null
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($exitCode -ne 0) {
        Add-Result -Name "containers" -Ok $false -Detail "docker ps 失败（Docker Desktop 可能未启动）"
        return
    }
    $rows = @($lines | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($rows.Count -eq 0) {
        Add-Result -Name "containers" -Ok $false -Detail "未找到前缀为 $ContainerPrefix 的容器"
        return
    }
    $problems = New-Object System.Collections.ArrayList
    foreach ($row in $rows) {
        $parts = ([string]$row).Split("|")
        if ($parts.Count -lt 3) { continue }
        $name = $parts[0]
        $state = $parts[1]
        $status = $parts[2]
        if ($state -ne "running") {
            $null = $problems.Add("$name=$state")
        } elseif ($status -match "unhealthy") {
            $null = $problems.Add("$name=unhealthy")
        }
    }
    if ($problems.Count -gt 0) {
        Add-Result -Name "containers" -Ok $false -Detail ("异常：" + ($problems -join "，"))
    } else {
        Add-Result -Name "containers" -Ok $true -Detail "$($rows.Count) 个容器运行中且无 unhealthy"
    }
}

function Test-Certificate {
    if ([string]::IsNullOrWhiteSpace($Domain)) {
        return
    }
    $client = $null
    $stream = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $connect = $client.BeginConnect($Domain, 443, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne([TimeSpan]::FromSeconds($TimeoutSeconds))) {
            Add-Result -Name "certificate" -Ok $false -Detail "连接 $Domain:443 超时"
            return
        }
        $client.EndConnect($connect)
        $validationCallback = [System.Net.Security.RemoteCertificateValidationCallback] {
            param($sender, $certificate, $chain, $errors)
            return $true
        }
        $stream = New-Object System.Net.Security.SslStream($client.GetStream(), $false, $validationCallback)
        $stream.AuthenticateAsClient($Domain)
        $certificate = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($stream.RemoteCertificate)
        $days = [Math]::Floor(($certificate.NotAfter.ToUniversalTime() - [DateTime]::UtcNow).TotalDays)
        $ok = $days -ge $CertMinDays
        Add-Result -Name "certificate" -Ok $ok -Detail "$Domain 证书剩余 $days 天（阈值 $CertMinDays，到期 $($certificate.NotAfter.ToString('yyyy-MM-dd'))）"
    } catch {
        Add-Result -Name "certificate" -Ok $false -Detail "检查 $Domain 证书失败：$($_.Exception.Message)"
    } finally {
        if ($null -ne $stream) { $stream.Dispose() }
        if ($null -ne $client) { $client.Close() }
    }
}

function Send-Alert {
    param([Parameter(Mandatory = $true)][string]$Text)
    if ([string]::IsNullOrWhiteSpace($WebhookUrl)) {
        return
    }
    try {
        $payload = @{ msgtype = "text"; text = @{ content = $Text } } | ConvertTo-Json -Depth 4
        # PS 5.1 的 Invoke-WebRequest 对字符串 body 按 ASCII 编码，中文会变成 "?"；显式转 UTF-8 字节。
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)
        $null = Invoke-WebRequest -Uri $WebhookUrl -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes -UseBasicParsing -TimeoutSec $TimeoutSeconds
        Write-Host "[ALERT] webhook 已发送" -ForegroundColor Yellow
    } catch {
        Write-Host "[ALERT] webhook 发送失败：$($_.Exception.Message)" -ForegroundColor Red
    }
}

# ---------------------------------------------------------------------------
Write-Host "MathHub 监控探针  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor White

Test-Health
Test-Disk
Test-Containers
Test-Certificate
if ($ForceFail) {
    Add-Result -Name "self-test" -Ok $false -Detail "强制失败（-ForceFail），用于验证告警链路"
}

$failed = @($script:results | Where-Object { -not $_.Ok })
foreach ($result in $script:results) {
    $prefix = if ($result.Ok) { "[OK]  " } else { "[FAIL]" }
    $color = if ($result.Ok) { "Green" } else { "Red" }
    Write-Host ("{0} {1,-12} {2}" -f $prefix, $result.Name, $result.Detail) -ForegroundColor $color
}

$summary = if ($failed.Count -eq 0) { "全部通过（$($script:results.Count) 项）" } else { "失败 $($failed.Count) / $($script:results.Count) 项" }
Write-Host "结果：$summary" -ForegroundColor $(if ($failed.Count -eq 0) { "Green" } else { "Red" })

if (-not [string]::IsNullOrWhiteSpace($LogPath)) {
    $logDirectory = Split-Path -Parent $LogPath
    if (-not [string]::IsNullOrWhiteSpace($logDirectory) -and -not (Test-Path -LiteralPath $logDirectory)) {
        $null = New-Item -ItemType Directory -Path $logDirectory -Force
    }
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), (($script:results | ForEach-Object {
        "{0}={1}" -f $_.Name, $(if ($_.Ok) { "ok" } else { "FAIL:" + $_.Detail })
    }) -join " | ")
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

if ($failed.Count -gt 0) {
    $alertText = "[MathHub] 监控告警 $(Get-Date -Format 'MM-dd HH:mm')`n" + (($failed | ForEach-Object { "- $($_.Name)：$($_.Detail)" }) -join "`n")
    Send-Alert -Text $alertText
    exit 1
}
exit 0
