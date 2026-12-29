param(
    [Parameter(Mandatory = $true)][string]$EurekaUrl,
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$RuntimeDirectory
)
$ErrorActionPreference = 'Stop'
$service = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backend = Split-Path $service -Parent
. (Join-Path $backend 'chatbot-runner.ps1')

# Test state is isolated from the real runner's logs and existing processes.
function Get-ChatbotU01Paths {
    return @{
        Service = $service
        Python = Join-Path $service '.venv\Scripts\python.exe'
        Runtime = $RuntimeDirectory
        Metadata = Join-Path $RuntimeDirectory 'chatbot-service.pid'
    }
}

$env:CHATBOT_PORT = [string]$Port
$env:EUREKA_DEFAULT_ZONE = $EurekaUrl
$env:CHATBOT_U01_FIXTURE_ENABLED = 'true'
$homeLine = Get-Content -LiteralPath (Join-Path $service '.venv\pyvenv.cfg') | Where-Object { $_ -match '^home = ' } | Select-Object -First 1
$basePython = Join-Path $homeLine.Substring(7) 'python.exe'
$unrelated = Start-Process -FilePath $basePython -ArgumentList @('-c', '"import time; time.sleep(90)"') -WindowStyle Hidden -PassThru
try {
    Start-ChatbotU01Process
    $paths = Get-ChatbotU01Paths
    $original = Get-Content -Raw -LiteralPath $paths.Metadata
    $metadata = $original | ConvertFrom-Json
    $metadata.startedAt = '2000-01-01T00:00:00.0000000Z'
    $metadata | ConvertTo-Json | Set-Content -LiteralPath $paths.Metadata -Encoding UTF8
    $rejected = $false
    try { Stop-ChatbotU01Process } catch { $rejected = $true }
    if (-not $rejected -or -not (Test-Path -LiteralPath $paths.Metadata)) {
        throw 'Mismatched process identity must preserve metadata and refuse stop.'
    }
    Set-Content -LiteralPath $paths.Metadata -Value $original -Encoding UTF8
    Stop-ChatbotU01Process
    if (Test-Path -LiteralPath $paths.Metadata) { throw 'Owned metadata was not cleaned.' }
    $unrelated.Refresh()
    if ($unrelated.HasExited) { throw 'Unrelated Python process was stopped.' }
    Write-Output 'PASS runner start, readiness, ownership rejection, graceful stop and unrelated Python isolation'
} finally {
    Stop-ChatbotU01Process
    if (-not $unrelated.HasExited) { Stop-Process -InputObject $unrelated -Force }
}
