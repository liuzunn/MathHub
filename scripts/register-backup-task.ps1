<#
.SYNOPSIS
    注册 / 注销 MathHub 每日备份计划任务。
.DESCRIPTION
    任务以当前 Windows 账号运行 daily-backup.ps1，默认每天 02:30 执行，
    备份到 D:\MathHubBackups，保留最近 14 天。注册需要管理员权限（RunLevel Highest）。
.EXAMPLE
    .\scripts\register-backup-task.ps1
.EXAMPLE
    .\scripts\register-backup-task.ps1 -At 03:15 -BackupRoot E:\MathHubBackups -KeepDays 30
.EXAMPLE
    .\scripts\register-backup-task.ps1 -Unregister
#>
[CmdletBinding()]
param(
    [string]$TaskName = "MathHub Daily Backup",
    [string]$At = "02:30",
    [string]$BackupRoot = "D:\MathHubBackups",
    [int]$KeepDays = 14,
    [switch]$CurrentUser,
    [switch]$Unregister
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)

if ($Unregister) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $existing) {
        Write-Host "计划任务不存在：$TaskName"
        exit 0
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "已注销计划任务：$TaskName" -ForegroundColor Green
    exit 0
}

if (-not $isAdmin -and -not $CurrentUser) {
    Write-Error "注册计划任务需要管理员权限；或追加 -CurrentUser 注册为当前用户任务（仅在登录会话中运行）。"
    exit 1
}

$dailyScript = Join-Path $PSScriptRoot "daily-backup.ps1"
if (-not (Test-Path -LiteralPath $dailyScript -PathType Leaf)) {
    Write-Error "找不到每日备份脚本：$dailyScript"
    exit 1
}

try {
    $triggerTime = [datetime]::ParseExact($At, "HH:mm", [System.Globalization.CultureInfo]::InvariantCulture)
} catch {
    Write-Error "-At 必须是 HH:mm 格式，例如 02:30。"
    exit 1
}

if ($KeepDays -lt 1) {
    Write-Error "-KeepDays 必须大于等于 1。"
    exit 1
}

$arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -BackupRoot "{1}" -KeepDays {2}' -f `
    $dailyScript, $BackupRoot, $KeepDays
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Daily -At $triggerTime
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5) `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$runLevel = if ($CurrentUser) { "Limited" } else { "Highest" }
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel $runLevel

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "MathHub 每日备份：MySQL + uploads + Chroma，保留 $KeepDays 天。" `
    -Force | Out-Null

$task = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName
Write-Host "已注册计划任务：$($task.TaskName)" -ForegroundColor Green
Write-Host ("  触发时间：每天 {0}" -f $At)
Write-Host ("  备份目录：{0}（保留 {1} 天）" -f $BackupRoot, $KeepDays)
Write-Host ("  下次运行：{0}" -f $info.NextRunTime)
Write-Host ""
Write-Host "可立即验证一次：Start-ScheduledTask -TaskName `"$TaskName`""
Write-Host "查看结果：Get-ScheduledTaskInfo -TaskName `"$TaskName`"；日志：$BackupRoot\backup.log"
Write-Host "注意：任务依赖 Docker Desktop，请把它设为开机自启并保持已登录会话。"
if ($CurrentUser) { Write-Host "当前为用户身份（-CurrentUser）：任务只在当前账号登录时运行。" -ForegroundColor Yellow }
