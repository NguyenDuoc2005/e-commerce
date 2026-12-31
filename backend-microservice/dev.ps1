param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'up', 'start', 'stop', 'status', 'seed', 'test', 'e2e')]
    [string]$Command = 'help',
    [ValidateSet('plan', 'prepare', 'apply', 'verify', 'new-service')]
    [string]$Task = 'plan',
    [string]$Service,
    [string]$Name,
    [ValidateSet('list', 'smoke', 'full', 'admin', 'cart', 'catalog', 'checkout',
        'dispute', 'order-payout', 'promotion', 'registration', 'report', 'social')]
    [string]$Flow = 'list',
    [hashtable]$FlowParameters = @{},
    [ValidateSet('tooling', 'seed', 'seed-mysql', 'chatbot', 'chatbot-mysql')]
    [string]$Suite = 'tooling',
    [switch]$SkipBuild,
    [switch]$WithChatbot,
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
$seedCli = Join-Path $PSScriptRoot 'tools\demo_seed\cli.py'
$flows = @('admin', 'cart', 'catalog', 'checkout', 'dispute', 'order-payout',
    'promotion', 'registration', 'report', 'social', 'full')

if ($Command -eq 'help') {
    @'
Backend local tools (run from repository root or any working directory)
  .\backend-microservice\dev.ps1 up [-SkipBuild]       Full demo + chatbot + FE
  .\backend-microservice\dev.ps1 start [-WithChatbot]  Backend without seeding
  .\backend-microservice\dev.ps1 stop                Stop owned backend processes
  .\backend-microservice\dev.ps1 status              Read-only application health
  .\backend-microservice\dev.ps1 seed -Task plan|prepare|apply|verify|new-service
      [-Service chatbot] [-Name example]
  .\backend-microservice\dev.ps1 test -Suite tooling|seed|seed-mysql|chatbot|chatbot-mysql
  .\backend-microservice\dev.ps1 e2e -Flow list|smoke|full|<domain>
      [-FlowParameters @{Label='CLEAN1'; ...}]
  Add -Plan to show the resolved command without running it.

up/apply add demo data and preserve existing rows. start/stop change processes.
Domain/full E2E creates test data; full also stops/restarts services. No auto-reset.
See tools/README.md and tools/demo_seed/README.md.
'@ | Write-Output
    return
}
if ($Command -eq 'e2e' -and $Flow -eq 'list') {
    Write-Output 'smoke: read-only health, demo login, search, chatbot owner isolation'
    $flows | ForEach-Object { Write-Output "${_}: existing business E2E; writes test data" }
    return
}

$executable = 'python'
$arguments = @('-u', '-B')
$workingDirectory = $PSScriptRoot
$parameters = @{}
$script = $null
switch ($Command) {
    'up' {
        $arguments += @($seedCli, 'up')
        if ($SkipBuild) { $arguments += '--skip-build' }
        if ($Service) { throw 'up runs the full stack. Use seed -Service to select datasets.' }
    }
    'seed' {
        $arguments += @($seedCli, $Task)
        if ($Service) { $arguments += @('--service', $Service) }
        if ($Name) { $arguments += @('--name', $Name) }
    }
    'start' {
        $script = Join-Path $PSScriptRoot 'tools\local\start-backend.ps1'
        if ($SkipBuild) { $parameters.SkipBuild = $true }
        if ($WithChatbot) { $parameters.WithChatbot = $true }
    }
    'stop' { $script = Join-Path $PSScriptRoot 'tools\local\stop-all.ps1' }
    'status' { $arguments += (Join-Path $PSScriptRoot 'tools\local\status.py') }
    'test' {
        switch ($Suite) {
            'tooling' { $arguments += @('-m', 'unittest', 'discover', '-s', (Join-Path $PSScriptRoot 'tools\tests'), '-p', 'test_*.py') }
            'seed' { $arguments += @('-m', 'unittest', 'discover', '-s', (Join-Path $PSScriptRoot 'tools\demo_seed\tests'), '-p', 'test_seed.py') }
            'seed-mysql' { $arguments += (Join-Path $PSScriptRoot 'tools\demo_seed\tests\integration_mysql.py') }
            'chatbot' {
                $workingDirectory = Join-Path $PSScriptRoot 'chatbot-service'
                $executable = Join-Path $PSScriptRoot 'chatbot-service\.venv\Scripts\python.exe'
                $arguments += @('-m', 'pytest', (Join-Path $PSScriptRoot 'chatbot-service\tests'),
                    '-c', (Join-Path $PSScriptRoot 'chatbot-service\pyproject.toml'), '-q', '--strict-markers',
                    '-m', '(boundary or history or limits or adapters or products or operations or orders) and not integration and not live')
            }
            'chatbot-mysql' {
                $workingDirectory = Join-Path $PSScriptRoot 'chatbot-service'
                $executable = Join-Path $PSScriptRoot 'chatbot-service\.venv\Scripts\python.exe'
                $arguments += (Join-Path $PSScriptRoot 'chatbot-service\tests\integration_u03.py')
            }
        }
    }
    'e2e' {
        if ($Flow -eq 'smoke') {
            $arguments += (Join-Path $PSScriptRoot 'tools\e2e\smoke.py')
        } else {
            $file = if ($Flow -eq 'full') { 'e2e-full-regression.ps1' } else { "e2e-$Flow-flow.ps1" }
            $script = Join-Path $PSScriptRoot "tools\e2e\$file"
            $parameters = $FlowParameters
        }
    }
}
if ($script) {
    if (-not (Test-Path -LiteralPath $script -PathType Leaf)) { throw 'Tool script not found.' }
    if ($Plan) {
        @{Kind='powershell'; File=$script; Parameters=$parameters} | ConvertTo-Json -Depth 5
        return
    }
    & $script @parameters
} else {
    if ($Plan) {
        @{Kind='native'; File=$executable; Arguments=$arguments; WorkingDirectory=$workingDirectory} | ConvertTo-Json -Depth 5
        return
    }
    $previousJavaHome = $env:JAVA_HOME
    if ($Command -eq 'test' -and $Suite -eq 'chatbot-mysql') {
        . (Join-Path $PSScriptRoot 'tools\local\java.ps1')
        $java = Resolve-LocalJava
        $env:JAVA_HOME = Split-Path (Split-Path $java -Parent) -Parent
    }
    Push-Location -LiteralPath $workingDirectory
    try {
        & $executable @arguments
        if ($LASTEXITCODE -ne 0) { throw "dev $Command failed with exit code $LASTEXITCODE" }
    } finally {
        Pop-Location
        $env:JAVA_HOME = $previousJavaHome
    }
}
