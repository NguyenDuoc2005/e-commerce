# Dot-sourcing only defines helpers. Nothing runs unless -WithChatbot is selected.
function Get-ChatbotU01Paths {
    $backendDir = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
    $serviceDir = Join-Path $backendDir 'chatbot-service'
    $runtimeDir = Join-Path $backendDir 'logs'
    return @{
        Service = $serviceDir
        Python = Join-Path $serviceDir '.venv\Scripts\python.exe'
        Runtime = $runtimeDir
        Metadata = Join-Path $runtimeDir 'chatbot-service.pid'
    }
}

function Assert-ChatbotU01ReadyToStart {
    $paths = Get-ChatbotU01Paths
    if ([string]::IsNullOrWhiteSpace($env:SECURITY_GATEWAY_TOKEN)) {
        throw 'SECURITY_GATEWAY_TOKEN is required for -WithChatbot.'
    }
    if (-not (Test-Path -LiteralPath $paths.Python)) {
        throw 'Create chatbot-service/.venv and install requirements.txt first.'
    }
    $checkInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $checkInfo.FileName = $paths.Python
    $checkInfo.Arguments = '-B -m chatbot_service --check'
    $checkInfo.WorkingDirectory = $paths.Service
    $checkInfo.UseShellExecute = $false
    $checkInfo.CreateNoWindow = $true
    $checkProcess = [System.Diagnostics.Process]::Start($checkInfo)
    if (-not $checkProcess.WaitForExit(15000)) {
        $checkProcess.Kill()
        throw 'Chatbot U01 preflight timed out.'
    }
    if ($checkProcess.ExitCode -ne 0) {
        throw "Chatbot U01 preflight failed with exit code $($checkProcess.ExitCode)."
    }
    if (Test-Path -LiteralPath $paths.Metadata) {
        throw 'Chatbot process metadata already exists. Verify and stop that instance first.'
    }
}

function Start-ChatbotU01Process {
    Assert-ChatbotU01ReadyToStart
    $paths = Get-ChatbotU01Paths
    New-Item -ItemType Directory -Force -Path $paths.Runtime | Out-Null
    $stopFile = Join-Path $paths.Runtime ("chatbot-stop-" + [guid]::NewGuid().ToString() + '.signal')
    $instanceUuid = [guid]::NewGuid().ToString()
    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $paths.Python
    $startInfo.Arguments = '-B -m chatbot_service --stop-file "' + $stopFile + '"'
    $startInfo.WorkingDirectory = $paths.Service
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    # Keep only OS bootstrap variables and explicitly supported service settings.
    $inherited = @{}
    foreach ($name in @('SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'PATH', 'USERPROFILE',
            'SECURITY_GATEWAY_TOKEN', 'CHATBOT_HOST', 'CHATBOT_PORT',
            'EUREKA_DEFAULT_ZONE', 'CHATBOT_DB_HOST', 'CHATBOT_DB_PORT',
            'CHATBOT_DB_NAME', 'CHATBOT_DB_USER', 'CHATBOT_DB_PASSWORD',
            'CHATBOT_DAILY_MESSAGES', 'CHATBOT_TURN_LEASE_SECONDS', 'CHATBOT_CLEANUP_INTERVAL_SECONDS',
            'CHATBOT_LLM_ENABLED', 'GATEWAY_BASE_URL', 'LLM_PROVIDER', 'LLM_MODEL',
            'CHATBOT_MAX_TOOL_ROUNDS', 'CHATBOT_ORDERS_ENABLED')) {
        $value = [Environment]::GetEnvironmentVariable($name, 'Process')
        if ($null -ne $value) { $inherited[$name] = $value }
    }
    $startInfo.EnvironmentVariables.Clear()
    foreach ($name in $inherited.Keys) { $startInfo.EnvironmentVariables[$name] = $inherited[$name] }
    if ($env:CHATBOT_LLM_ENABLED -eq 'true') {
        $startInfo.EnvironmentVariables['ANTHROPIC_API_KEY'] = $env:ANTHROPIC_API_KEY
    }
    $startInfo.EnvironmentVariables['CHATBOT_INSTANCE_ID'] = $instanceUuid
    $process = [System.Diagnostics.Process]::Start($startInfo)
    $metadata = @{
        pid = $process.Id
        startedAt = $process.StartTime.ToUniversalTime().ToString('o')
        executable = $paths.Python
        serviceDir = $paths.Service
        stopFile = $stopFile
        instanceId = $instanceUuid
    }
    $metadata | ConvertTo-Json | Set-Content -LiteralPath $paths.Metadata -Encoding UTF8
    $port = if ($env:CHATBOT_PORT) { [int]$env:CHATBOT_PORT } else { 8092 }
    $hostIp = if ($env:CHATBOT_HOST) { $env:CHATBOT_HOST } else { '127.0.0.1' }
    $authority = if ($hostIp.Contains(':')) { "[$hostIp]" } else { $hostIp }
    $deadline = (Get-Date).AddSeconds(40)
    do {
        if ($process.HasExited) { throw 'Chatbot exited before readiness.' }
        try {
            $health = Invoke-RestMethod -Uri "http://${authority}:$port/health/ready" -TimeoutSec 2
            if ($health.status -eq 'UP') {
                Write-Host "Started chatbot-service U03, pid $($process.Id), port $port"
                return
            }
        } catch {}
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    Stop-ChatbotU01Process
    throw 'Chatbot did not become ready. Check Eureka connectivity.'
}

function Stop-ChatbotU01Process {
    $paths = Get-ChatbotU01Paths
    if (-not (Test-Path -LiteralPath $paths.Metadata)) { return }
    $metadata = Get-Content -Raw -LiteralPath $paths.Metadata | ConvertFrom-Json
    $process = Get-Process -Id $metadata.pid -ErrorAction SilentlyContinue
    if ($process) {
        $details = Get-CimInstance Win32_Process -Filter "ProcessId = $($metadata.pid)"
        $expectedStopParent = [IO.Path]::GetFullPath($paths.Runtime)
        $actualStopParent = [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($metadata.stopFile))
        if ($process.Path -ne $paths.Python -or $metadata.executable -ne $paths.Python -or
                $metadata.serviceDir -ne $paths.Service -or
                $process.StartTime.ToUniversalTime().ToString('o') -ne $metadata.startedAt -or
                $actualStopParent -ne $expectedStopParent -or
                [IO.Path]::GetFileName($metadata.stopFile) -notmatch '^chatbot-stop-[a-f0-9-]+\.signal$' -or
                -not $details.CommandLine.Contains('-m chatbot_service') -or
                -not $details.CommandLine.Contains($metadata.stopFile)) {
            throw 'Cannot establish ownership of chatbot process. Metadata preserved.'
        }
        New-Item -ItemType File -Path $metadata.stopFile -Force | Out-Null
        if (-not $process.WaitForExit(15000)) {
            # Recheck the same process identity before a bounded forced shutdown.
            if ($process.StartTime.ToUniversalTime().ToString('o') -eq $metadata.startedAt) {
                # Windows venv launchers may own a base-interpreter child. Stop only
                # children of this exact launcher carrying this exact stop-file path.
                $workers = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($process.Id)" |
                    Where-Object { $_.Name -eq 'python.exe' -and
                        $_.CommandLine.Contains('-m chatbot_service') -and
                        $_.CommandLine.Contains($metadata.stopFile) })
                foreach ($worker in $workers) {
                    $current = Get-CimInstance Win32_Process -Filter "ProcessId = $($worker.ProcessId)" -ErrorAction SilentlyContinue
                    if ($current -and $current.ParentProcessId -eq $process.Id -and
                            $current.CreationDate -eq $worker.CreationDate -and
                            $current.CommandLine -eq $worker.CommandLine) {
                        Stop-Process -Id $current.ProcessId -Force -ErrorAction SilentlyContinue
                    }
                }
                Stop-Process -InputObject $process -Force
            }
            Write-Warning 'Chatbot required forced stop. Eureka lease may need to expire.'
        }
        if (Test-Path -LiteralPath $metadata.stopFile) {
            Remove-Item -LiteralPath $metadata.stopFile -Force
        }
    }
    Remove-Item -LiteralPath $paths.Metadata -Force
    Write-Host 'Stopped owned chatbot-service process.'
}
