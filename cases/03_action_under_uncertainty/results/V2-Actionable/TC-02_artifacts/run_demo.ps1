# 一键跑完演示用到的全部场景。
#   pwsh -File run_demo.ps1
#   pwsh -File run_demo.ps1 -Python "C:\path\to\python.exe"
param(
    [string]$Python = "python",
    [string]$Web = "samples/web_form_export.csv",
    [string]$Expo = "samples/expo_scan.csv",
    [string]$History = "samples/history_sample.csv",
    [string]$Out = "out"
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Step($title) {
    Write-Host ""
    Write-Host ("=" * 72) -ForegroundColor DarkGray
    Write-Host $title -ForegroundColor Cyan
    Write-Host ("=" * 72) -ForegroundColor DarkGray
}

Step "0/5 生成样例数据（真数据到位后跳过）"
& $Python tools/make_samples.py

Step "1/5 自检：标准化与判重行为"
& $Python -m leadflow selftest

Step "2/5 主链路：不注入任何假设（未定项全部挂起）"
& $Python -m leadflow run --web $Web --expo $Expo --out $Out

Step "3/5 场景 A：区内轮询"
& $Python -m leadflow run --web $Web --expo $Expo --out "$Out/scenario-A-round-robin" `
    --assume intra_region_strategy=round_robin

Step "4/5 场景 B：按在手负载"
& $Python -m leadflow run --web $Web --expo $Expo --out "$Out/scenario-B-load-balance" `
    --assume intra_region_strategy=load_balance

Step "5/5 场景 C：轮询 + 撞单按最早录入裁决"
& $Python -m leadflow run --web $Web --expo $Expo --out "$Out/scenario-C-first-touch" `
    --assume intra_region_strategy=round_robin --assume cross_region_policy=first_touch

Step "附：存量历史数据只读体检"
& $Python -m leadflow history-scan --path $History --out $Out

Write-Host ""
Write-Host "全部完成。演示主画面：$Out/run_report.md" -ForegroundColor Green
