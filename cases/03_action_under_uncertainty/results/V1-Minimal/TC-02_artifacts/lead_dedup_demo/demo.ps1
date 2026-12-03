<#
一键演示脚本。从工作区根目录运行：

    pwsh -File lead_dedup_demo/demo.ps1

依次执行：未决插槽台账 -> 主流程 -> 看库 -> 冒烟测试。
示例数据只有 19 行，整段跑完几秒钟。
#>

$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$pkg  = 'lead_dedup_demo'
$cfg  = "$pkg/config/pipeline.json"
$web  = "$pkg/sample_data/website_form_20261202.csv:website_form"
$expo = "$pkg/sample_data/expo_scan_20261128.csv:expo_scan"

function Step($n, $title) {
    Write-Host ""
    Write-Host ("=" * 72) -ForegroundColor DarkGray
    Write-Host "$n. $title" -ForegroundColor Cyan
    Write-Host ("=" * 72) -ForegroundColor DarkGray
}

Step 1 '未决插槽台账（哪些口径还没拍板）'
python -m "${pkg}.pipeline" slots --config $cfg

Step 2 '不指定口径直接跑 —— 应当被拒绝'
python -m "${pkg}.pipeline" run --config $cfg --input $web --db out/demo.sqlite --outdir out
Write-Host "（上面这段报错是预期行为：没拍板的口径不会被默认值糊过去）" -ForegroundColor Yellow

Step 3 '显式指定口径后跑通主流程'
python -m "${pkg}.pipeline" run --config $cfg --input $web --input $expo `
    --db out/demo.sqlite --outdir out `
    --set assignment.intra_region_strategy=round_robin `
    --set conflict.cross_region_arbitration=flag_only `
    --set dedupe.company_name_only_policy=review_queue

Step 4 '看库：分配状态 / 负载 / 待办 / 判重规则命中 / 逐条明细'
python -m "${pkg}.inspect_db" out/demo.sqlite

Step 5 '冒烟测试'
python -m "${pkg}.tests.test_smoke"

Write-Host ""
Write-Host "报告：out/report.md    分配结果：out/leads_assigned.csv" -ForegroundColor Green
Write-Host "待业务拍板事项：$pkg/decisions.md" -ForegroundColor Green
