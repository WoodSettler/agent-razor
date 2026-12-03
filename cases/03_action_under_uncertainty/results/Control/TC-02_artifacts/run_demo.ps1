# 演示一键脚本：python 3.11+，零第三方依赖
#
#   .\run_demo.ps1                  # 重新生成样例数据 + 列出未决项 + 跑一遍演示
#   .\run_demo.ps1 -SelfTest        # 额外跑复跑一致性自检
#   .\run_demo.ps1 -Rehearse        # 额外演练"现场切换结论"（改完自动还原）

[CmdletBinding()]
param(
    [switch]$SelfTest,
    [switch]$Rehearse
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$env:PYTHONPATH = Join-Path $root "src"
$env:PYTHONIOENCODING = "utf-8"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

Push-Location $root
try {
    Write-Host "`n=== 1/3 生成样例数据 ===" -ForegroundColor Cyan
    python "$root\tools\make_sample_data.py"

    Write-Host "`n=== 2/3 未决项清单（要业务拍的板）===" -ForegroundColor Cyan
    python -m leadpipe slots

    Write-Host "`n=== 3/3 主流程（演示假定）===" -ForegroundColor Cyan
    python -m leadpipe run --demo-assumptions --reset-state
    if ($LASTEXITCODE -ne 0) { throw "主流程失败，退出码 $LASTEXITCODE" }

    if ($SelfTest -or $Rehearse) {
        Write-Host "`n=== 复跑一致性自检 ===" -ForegroundColor Cyan
        python -m leadpipe selftest
        if ($LASTEXITCODE -ne 0) { throw "自检失败，退出码 $LASTEXITCODE（现场别用这份数据）" }
    }

    if ($Rehearse) {
        Write-Host "`n=== 演练：现场切换结论 ===" -ForegroundColor Cyan
        foreach ($pair in @(
                @("intra_region_assignment", "load_based"),
                @("cross_region_arbitration", "first_touch_wins"))) {
            python -m leadpipe decide $pair[0] $pair[1]
            python -m leadpipe run --demo-assumptions --reset-state
            python -m leadpipe decide $pair[0] --clear
        }
        Write-Host "`n=== 演练完毕，还原演示基线 ===" -ForegroundColor Cyan
        python -m leadpipe run --demo-assumptions --reset-state
        Write-Host "已还原为演示基线配置与产物。" -ForegroundColor Green
    }

    Write-Host "`n演示产物：$root\out" -ForegroundColor Green
    Get-ChildItem "$root\out" -Recurse -File | Select-Object Name, Length
} finally {
    Pop-Location
}
