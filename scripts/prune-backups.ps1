<#
.SYNOPSIS
    删除过期的 MathHub 备份目录（默认只预演，不真正删除）。
.DESCRIPTION
    仅匹配 backup.ps1 生成的 <yyyyMMdd-HHmmss> 目录名，其他文件/目录一律忽略。
    必须先运行备份脚本确认备份可用，再启用本脚本。
.PARAMETER BackupRoot
    备份根目录，默认 <仓库根>\backups。
.PARAMETER KeepDays
    保留最近多少天的备份，默认 14。
.PARAMETER Apply
    真正执行删除；不加该开关时只列出将被删除的目录与总大小。
.EXAMPLE
    .\scripts\prune-backups.ps1 -BackupRoot D:\MathHubBackups
.EXAMPLE
    .\scripts\prune-backups.ps1 -BackupRoot D:\MathHubBackups -KeepDays 14 -Apply
#>
[CmdletBinding()]
param(
    [string]$BackupRoot = "",
    [int]$KeepDays = 14,
    [switch]$Apply
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($KeepDays -lt 1) {
    Write-Error "KeepDays 必须大于等于 1。"
    exit 1
}

$repoRoot = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($BackupRoot)) {
    $BackupRoot = Join-Path $repoRoot "backups"
}
if (-not [System.IO.Path]::IsPathRooted($BackupRoot)) {
    $BackupRoot = Join-Path $repoRoot $BackupRoot
}
if (-not (Test-Path -LiteralPath $BackupRoot -PathType Container)) {
    Write-Host "备份目录不存在，无需清理：$BackupRoot"
    exit 0
}

$cutoff = (Get-Date).AddDays(-$KeepDays)
$pattern = '^\d{8}-\d{6}(-\d+)?$'
$candidates = Get-ChildItem -LiteralPath $BackupRoot -Directory |
    Where-Object { $_.Name -match $pattern -and $_.LastWriteTime -lt $cutoff } |
    Sort-Object LastWriteTime

if (-not $candidates) {
    Write-Host "没有超过 $KeepDays 天的备份（截止 $($cutoff.ToString('yyyy-MM-dd HH:mm'))）。"
    exit 0
}

$totalBytes = ($candidates | ForEach-Object {
    (Get-ChildItem -LiteralPath $_.FullName -Recurse -File -ErrorAction SilentlyContinue |
        Measure-Object -Property Length -Sum).Sum
} | Measure-Object -Sum).Sum
if ($null -eq $totalBytes) { $totalBytes = 0 }

Write-Host "备份根目录：$BackupRoot"
Write-Host "保留策略：最近 $KeepDays 天（截止 $($cutoff.ToString('yyyy-MM-dd HH:mm'))）"
Write-Host ("待清理：{0} 个目录，约 {1:N2} MB" -f $candidates.Count, ($totalBytes / 1MB))
foreach ($item in $candidates) {
    Write-Host ("  - {0}  {1}" -f $item.Name, $item.LastWriteTime.ToString("yyyy-MM-dd HH:mm"))
}

if (-not $Apply) {
    Write-Host ""
    Write-Host "当前为预演模式，未删除任何文件。确认无误后追加 -Apply 执行。" -ForegroundColor Yellow
    exit 0
}

foreach ($item in $candidates) {
    try {
        Remove-Item -LiteralPath $item.FullName -Recurse -Force
        Write-Host "已删除 $($item.Name)"
    } catch {
        Write-Error "删除 $($item.Name) 失败：$($_.Exception.Message)"
        exit 1
    }
}
Write-Host "清理完成。" -ForegroundColor Green
