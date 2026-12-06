param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$RunDirectory
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
New-Item -ItemType Directory -Force -Path $RunDirectory | Out-Null
$log = Join-Path $RunDirectory 'collector.log'
$status = Join-Path $RunDirectory 'status.json'
Set-Location $repo
$started = (Get-Date).ToUniversalTime().ToString('o')
@{ state='running'; started_at=$started; pid=$PID; log=$log } | ConvertTo-Json | Set-Content -Encoding UTF8 $status
$exitCode = 1
try {
    & $Python -u -m services.source_geo.run_vworld_iap *>> $log
    $exitCode = $LASTEXITCODE
} catch {
    $_.Exception.GetType().FullName | Add-Content -Encoding UTF8 $log
}
$state = if ($exitCode -eq 0) { 'finished_review_partial_coverage' } else { 'failed' }
$title = if ($exitCode -eq 0) { '계획 공간자료 수집 처리 종료' } else { '계획 공간자료 수집 오류' }
$message = if ($exitCode -eq 0) { '부분 구역과 수집 결과를 검토하세요.' } else { '수집이 중단되었습니다. 로그를 확인하세요.' }
@{ state=$state; started_at=$started; ended_at=(Get-Date).ToUniversalTime().ToString('o'); exit_code=$exitCode; log=$log } | ConvertTo-Json | Set-Content -Encoding UTF8 $status
try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $icon = New-Object System.Windows.Forms.NotifyIcon
    $icon.Icon = [System.Drawing.SystemIcons]::Information
    $icon.Visible = $true
    $icon.ShowBalloonTip(15000, $title, $message, [System.Windows.Forms.ToolTipIcon]::Info)
    Start-Sleep -Seconds 16
    $icon.Dispose()
} catch {
    'Desktop notification failed; see status.json.' | Add-Content -Encoding UTF8 $log
}
exit $exitCode
