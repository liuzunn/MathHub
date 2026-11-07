<#
.SYNOPSIS
    MathHub 每日备份包装脚本：执行备份、按保留天数清理旧备份，并追加写入日志。
.DESCRIPTION
    供 Windows 计划任务调用。备份失败时保留现场、写入日志并以退出码 1 结束，
    便于计划任务历史记录或外部监控发现失败。
.EXAMPLE
    .\scripts\daily-backup.ps1 -BackupRoot D:\MathHubBackups -KeepDays 14
#>
[CmdletBinding()]
param(
    [string]$BackupRoot = "D:\MathHubBackups",
    [int]$KeepDays = 14,
    [string]$Project = "mathhub-prod"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$backupScript = Join-Path $PSScriptRoot "backup.ps1"
$pruneScript = Join-Path $PSScriptRoot "prune-backups.ps1"

if (-not (Test-Path -LiteralPath $backupScript -PathType Leaf)) {
    Write-Error "找不到备份脚本：$backupScript"
    exit 1
}
if (-not (Test-Path -LiteralPath $BackupRoot -PathType Container)) {
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
}

$logPath = Join-Path $BackupRoot "backup.log"
if ((Test-Path -LiteralPath $logPath -PathType Leaf) -and (Get-Item -LiteralPath $logPath).Length -gt 5MB) {
    Move-Item -LiteralPath $logPath -Destination ($logPath + ".1") -Force
}

function Write-Log {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
    Write-Host $line
}

Write-Log "开始每日备份（Project=$Project, BackupRoot=$BackupRoot, KeepDays=$KeepDays）"

# 在同一个 PowerShell 会话中调用，输出保持原生 Unicode，写入 UTF-8 日志不会乱码。
# backup.ps1 内部的 exit 只会结束它自身，调用方继续执行并据 $? 判断成败。
$backupOutput = & $backupScript -BackupRoot $BackupRoot -Project $Project *>&1
$backupExitCode = if ($?) { 0 } else { 1 }
$backupOutput | ForEach-Object { Write-Host $_ }
$backupOutput | Add-Content -LiteralPath $logPath -Encoding UTF8

if ($backupExitCode -ne 0) {
    Write-Log "备份失败（退出码 $backupExitCode）；跳过清理以保留现场。"
    exit $backupExitCode
}

Write-Log "备份成功，开始清理超过 $KeepDays 天的旧备份。"
$pruneOutput = & $pruneScript -BackupRoot $BackupRoot -KeepDays $KeepDays -Apply *>&1
$pruneExitCode = if ($?) { 0 } else { 1 }
$pruneOutput | ForEach-Object { Write-Host $_ }
$pruneOutput | Add-Content -LiteralPath $logPath -Encoding UTF8
if ($pruneExitCode -ne 0) {
    Write-Log "备份成功但清理失败，退出码 $pruneExitCode；请检查备份目录权限与磁盘。"
    exit $pruneExitCode
}

Write-Log "每日备份流程完成。"
