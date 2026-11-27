# 一键门禁（pytest + pyright 棘轮 + 全仓静态体检）
#
# 用法：
#   powershell -NoProfile -File tools/preflight.ps1 -Fast      # 日常：pytest -m "not slow" + pyright + 静态体检（约 60s）
#   powershell -NoProfile -File tools/preflight.ps1            # 提交前：全量 pytest + pyright + 静态体检（约 2.5 分钟）
#   powershell -NoProfile -File tools/preflight.ps1 -WithCoverage  # release 前：再加覆盖率门禁（约 5 分钟）
# 退出码：0 = 全部通过；1 = 有门禁失败；2 = 环境缺失（找不到 python）。

param(
    [switch]$Fast,
    [switch]$WithCoverage
)

$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
$failed = @()
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Write-Step($text) { Write-Host "`n=== $text ===" -ForegroundColor Cyan }

# python 解析：优先 py -3（Windows 官方启动器），其次 python，都没有就退出码 2。
# P292 起不再写死某一个解释器：这套脚本要能在别人的机器上跑，不能只在我这台成立。
$pyExe = $null
$pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    $pyExe = "py"; $pyArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pyExe = "python"; $pyArgs = @()
} else {
    Write-Host "找不到 python（py -3 / python 都不在 PATH 里）" -ForegroundColor Red
    Pop-Location
    exit 2
}

try {
    Write-Step "[1/3] pytest$(if ($Fast) { '（-m "not slow"）' } else { '（全量）' })"
    if ($Fast) { & $pyExe @pyArgs -m pytest -q -m "not slow" } else { & $pyExe @pyArgs -m pytest -q }
    if ($LASTEXITCODE -ne 0) { $failed += "pytest" }

    Write-Step "[2/3] pyright 棘轮（tools/check_types.ps1）"
    & powershell -NoProfile -File (Join-Path $PSScriptRoot "check_types.ps1")
    if ($LASTEXITCODE -ne 0) { $failed += "pyright" }

    Write-Step "[3/3] 全仓静态体检（tools/check_syntax.py：js 语法 / css 括号 / py 编译）"
    & $pyExe @pyArgs (Join-Path $PSScriptRoot "check_syntax.py")
    if ($LASTEXITCODE -ne 0) { $failed += "syntax" }

    if ($WithCoverage) {
        Write-Step "[+1] 覆盖率门禁（tools/check_coverage.ps1）"
        & powershell -NoProfile -File (Join-Path $PSScriptRoot "check_coverage.ps1")
        if ($LASTEXITCODE -ne 0) { $failed += "coverage" }
    }
}
finally {
    Pop-Location
}

$sw.Stop()
Write-Host ""
if ($failed.Count -eq 0) {
    Write-Host ("preflight 通过（{0:N1}s）：pytest / pyright{1} / 静态体检全部 OK" -f $sw.Elapsed.TotalSeconds, $(if ($WithCoverage) { " / coverage" } else { "" })) -ForegroundColor Green
    exit 0
}
Write-Host ("preflight 失败（{0:N1}s）：{1}" -f $sw.Elapsed.TotalSeconds, ($failed -join ", ")) -ForegroundColor Red
exit 1
