param(
  [string]$AdminUser = $env:MATHHUB_ADMIN_USER,
  [string]$AdminPassword = $env:MATHHUB_ADMIN_PASSWORD,
  [string]$StudentUser = $env:MATHHUB_STUDENT_USER,
  [string]$StudentPassword = $env:MATHHUB_STUDENT_PASSWORD,
  [string]$AcceptDir = "docs/analysis/acceptance/latest",
  [string]$ApiUrl = $env:MATHHUB_API_URL,
  [string]$WebUrl = $env:MATHHUB_WEB_URL
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "../../..")).Path
$out = Join-Path $root $AcceptDir
New-Item -ItemType Directory -Force -Path $out | Out-Null
if (-not $AdminUser -or -not $AdminPassword) { Write-Error "Set MATHHUB_ADMIN_USER and MATHHUB_ADMIN_PASSWORD"; exit 2 }
if (-not $StudentPassword) { Write-Error "Set MATHHUB_STUDENT_PASSWORD"; exit 2 }
if (-not $ApiUrl) { $ApiUrl = "http://127.0.0.1:8081" }
if (-not $WebUrl) { $WebUrl = "http://127.0.0.1:8081" }
$python = $env:MATHHUB_PYTHON
if (-not $python) { $python = "python" }
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $node) { Write-Error "node not found"; exit 2 }
if (-not $env:PLAYWRIGHT_BROWSERS_PATH -and $env:LOCALAPPDATA) {
  $defaultBrowsers = Join-Path $env:LOCALAPPDATA "ms-playwright"
  if (Test-Path $defaultBrowsers) { $env:PLAYWRIGHT_BROWSERS_PATH = $defaultBrowsers }
}
$env:MATHHUB_ADMIN_USER = $AdminUser
$env:MATHHUB_ADMIN_PASSWORD = $AdminPassword
$env:MATHHUB_STUDENT_USER = $StudentUser
$env:MATHHUB_STUDENT_PASSWORD = $StudentPassword
$env:MATHHUB_API_URL = $ApiUrl
$env:MATHHUB_WEB_URL = $WebUrl
$env:MATHHUB_ACCEPT_DIR = $out
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Write-Output "=== Phase 12 acceptance $stamp ==="
Write-Output "API=$ApiUrl WEB=$WebUrl OUT=$out"
Push-Location $root
try {
  Write-Output "--- catalog ---"; & $python "docs/analysis/acceptance/check_catalog.py"; $catalogExit = $LASTEXITCODE
  Write-Output "--- course materials + AI ---"; & $python "docs/analysis/acceptance/import_course_materials.py"; $courseExit = $LASTEXITCODE
  Write-Output "--- analysis API ---"; & $python "docs/analysis/acceptance/run_acceptance.py"; $apiExit = $LASTEXITCODE
  Write-Output "--- analysis UI ---"; & $node "docs/analysis/acceptance/run_ui_acceptance.mjs"; $uiExit = $LASTEXITCODE
  Write-Output "--- feature UI (tools/competitions/assistant) ---"; & $node "docs/analysis/acceptance/run_feature_ui.mjs"; $featureExit = $LASTEXITCODE
} finally { Pop-Location }
$passed = ($catalogExit -eq 0) -and ($courseExit -eq 0) -and ($apiExit -eq 0) -and ($uiExit -eq 0) -and ($featureExit -eq 0)
$summary = @(
  "Phase 12 acceptance report",
  "timestamp: $stamp",
  "api_url: $ApiUrl",
  "web_url: $WebUrl",
  "catalog_exit: $catalogExit",
  "course_import_exit: $courseExit",
  "analysis_api_exit: $apiExit",
  "analysis_ui_exit: $uiExit",
  "feature_ui_exit: $featureExit",
  ("result: " + $(if ($passed) { "PASS" } else { "FAIL" })),
  "evidence: $AcceptDir"
)
$summary | Set-Content -Encoding utf8 (Join-Path $out "acceptance-report.txt")
Write-Output ("=== RESULT: " + $(if ($passed) { "PASS" } else { "FAIL" }) + " ===")
Write-Output ("Evidence: " + $out)
exit $(if ($passed) { 0 } else { 1 })
