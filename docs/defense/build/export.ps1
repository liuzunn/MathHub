param(
    [string]$PptxPath = "",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $PptxPath) {
    $candidate = Get-ChildItem -Path $root -Filter "*.pptx" | Select-Object -First 1
    if (-not $candidate) { throw "No PPTX found in $root" }
    $PptxPath = $candidate.FullName
}
if (-not $OutDir) { $OutDir = Join-Path $root "render" }
if (-not (Test-Path $PptxPath)) { throw "PPTX not found: $PptxPath" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$ppt = New-Object -ComObject PowerPoint.Application
$pres = $ppt.Presentations.Open($PptxPath, $true, $false, $false)
$pres.Export($OutDir, "PNG", 1600, 900)
$pdf = [System.IO.Path]::ChangeExtension($PptxPath, ".pdf")
$pres.SaveAs($pdf, 32)
$pres.Close()
$ppt.Quit()
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($ppt) | Out-Null
Write-Output ("PDF: " + $pdf)
Write-Output ("PNG: " + $OutDir)
