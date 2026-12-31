<#
.SYNOPSIS
Start the local Java backend and chatbot. Does not seed/reset business data or start FE.
.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-chatbot.ps1
.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-chatbot.ps1 -SkipBuild
.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-chatbot.ps1 -WithClaude
.NOTES
Requires Docker Desktop running, Python 3.10+ and JDK 17+. Reuses existing Docker volumes.
No password prompt: reuses MYSQL_ROOT_PASSWORD from the existing MySQL container.
On first startup, Docker Compose supplies the project's configured MySQL password.
Stops owned backend processes before rotating the dedicated chatbot accounts. Runtime
credentials stay in memory; no .env, credential file, generated command file or SQL log.
Claude is opt-in. Set ANTHROPIC_API_KEY in the process environment before -WithClaude.
#>
[CmdletBinding()]
param(
    [switch]$SkipBuild,
    [switch]$WithClaude,
    [ValidateRange(1, 1000000)][int]$DailyMessages = 20,
    [ValidateRange(1, 3600)][int]$TurnLeaseSeconds = 60,
    [ValidateRange(1, 86400)][int]$CleanupIntervalSeconds = 3600,
    [ValidateRange(30, 900)][int]$InfrastructureTimeoutSeconds = 180
)

$ErrorActionPreference = 'Stop'
$VerbosePreference = 'SilentlyContinue'
$DebugPreference = 'SilentlyContinue'
$backend = Join-Path $PSScriptRoot 'backend-microservice'
$service = Join-Path $backend 'chatbot-service'
$compose = Join-Path $backend 'docker-compose.yml'
$localTools = Join-Path $backend 'tools\local'
$runScript = Join-Path $localTools 'run-all.ps1'
$stopScript = Join-Path $localTools 'stop-all.ps1'
$python = Join-Path $service '.venv\Scripts\python.exe'
$migrationUser = 'chatbot_migrator'
$runtimeUser = 'chatbot_runtime'
$savedEnvironment = @{}
$step = 'checking prerequisites'
$rootPassword = $migrationPassword = $runtimePassword = $gatewayToken = $internalToken = $null
$runtimeEnvironment = $migrationEnvironment = $runArguments = $mysqlEnvironment = $null

function Set-RunEnvironment {
    param([string]$Name, [AllowNull()][string]$Value)
    if (-not $savedEnvironment.ContainsKey($Name)) {
        $savedEnvironment[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process')
    }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'Process')
}

function New-RunSecret {
    $bytes = New-Object byte[] 32
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
        return ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
    } finally {
        [Array]::Clear($bytes, 0, $bytes.Length)
        $generator.Dispose()
    }
}

function ConvertTo-RunArgument {
    param([string]$Value)
    # Windows argv quoting, including a quoted path ending in a backslash.
    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') { return $Value }
    $escaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

function Invoke-RunNative {
    param(
        [string]$File,
        [string[]]$Arguments,
        [string]$InputText = '',
        [hashtable]$ExtraEnvironment = @{},
        [int]$TimeoutSeconds = 180,
        [switch]$AllowFailure
    )
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $File
    $info.Arguments = (($Arguments | ForEach-Object { ConvertTo-RunArgument $_ }) -join ' ')
    $info.WorkingDirectory = $service
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.UTF8Encoding]::new($false)
    $info.StandardErrorEncoding = [Text.UTF8Encoding]::new($false)
    # No unrelated provider keys, old DB credentials or bootstrap passwords in children.
    foreach ($name in @('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'MYSQL_PWD',
            'MYSQL_ROOT_PASSWORD', 'CHATBOT_DB_PASSWORD', 'DEMO_MYSQL_PASSWORD',
            'SECURITY_GATEWAY_TOKEN', 'SECURITY_INTERNAL_SERVICE_TOKEN')) {
        $info.EnvironmentVariables.Remove($name)
    }
    foreach ($name in $ExtraEnvironment.Keys) {
        $info.EnvironmentVariables[$name] = [string]$ExtraEnvironment[$name]
    }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $info
    try {
        if (-not $process.Start()) { throw 'Child process did not start.' }
        $outputTask = $process.StandardOutput.ReadToEndAsync()
        $errorTask = $process.StandardError.ReadToEndAsync()
        $process.StandardInput.Write($InputText)
        $process.StandardInput.Close()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill()
            throw 'Child process timed out.'
        }
        $result = [pscustomobject]@{
            ExitCode = $process.ExitCode
            Output = $outputTask.GetAwaiter().GetResult()
            ErrorText = $errorTask.GetAwaiter().GetResult()
        }
        if ($result.ExitCode -ne 0 -and -not $AllowFailure) {
            throw 'Child command failed. Its output was suppressed to protect credentials.'
        }
        return $result
    } finally {
        $process.Dispose()
    }
}

function Invoke-RunRootSql {
    param([string]$Sql, [switch]$AllowFailure)
    # docker reads MYSQL_PWD from its own environment; no password in docker argv.
    return Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose,
        'exec', '-T', '-e', 'MYSQL_PWD', 'mysql', 'mysql', '--protocol=TCP',
        '--host=127.0.0.1', '--user=root', '--connect-timeout=3', '--batch',
        '--skip-column-names', '--default-character-set=utf8mb4') `
        -InputText $Sql -ExtraEnvironment @{MYSQL_PWD=$rootPassword} `
        -TimeoutSeconds 15 -AllowFailure:$AllowFailure
}

function Get-RunContainerRootPassword {
    # Capture Docker metadata internally. Never send this output to the console.
    $containers = Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose,
        'ps', '--all', '--quiet', 'mysql')
    $ids = @($containers.Output -split '\s+' | Where-Object { $_ })
    if ($ids.Count -eq 0) { return $null }
    if ($ids.Count -ne 1 -or $ids[0] -notmatch '^[a-f0-9]{12,64}$') {
        throw 'Cannot establish the project MySQL container identity.'
    }
    $metadata = Invoke-RunNative -File $docker -Arguments @('inspect', '--format',
        '{{json .Config.Env}}', $ids[0])
    # Windows PowerShell 5.1 emits the JSON array as one pipeline object.
    # Wrapping that in @() would nest the array and hide all string entries.
    $entries = ConvertFrom-Json -InputObject $metadata.Output
    $values = @($entries | Where-Object { $_ -is [string] -and $_.StartsWith('MYSQL_ROOT_PASSWORD=') })
    if ($values.Count -gt 1) { throw 'MySQL password configuration is ambiguous.' }
    if ($values.Count -eq 1) { return $values[0].Substring('MYSQL_ROOT_PASSWORD='.Length) }
    return $null
}

function Wait-RunHealth {
    param([string]$Uri, [datetime]$Deadline, [string[]]$Statuses = @('UP'))
    do {
        try {
            $value = Invoke-RestMethod -Uri $Uri -TimeoutSec 3
            if ($value.status -in $Statuses) { return $value }
        } catch {}
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $Deadline)
    throw 'Health check timed out.'
}

try {
    # Validate paid-provider opt-in before stopping processes or touching infrastructure.
    $step = 'validating CHATBOT_LLM_ENABLED and Claude environment (ANTHROPIC_API_KEY, LLM_MODEL)'
    $enableClaude = $WithClaude -or ($env:CHATBOT_LLM_ENABLED -eq 'true')
    if ($env:CHATBOT_LLM_ENABLED -and $env:CHATBOT_LLM_ENABLED -notin @('true', 'false')) {
        throw 'CHATBOT_LLM_ENABLED must be true or false.'
    }
    if ($env:CHATBOT_ORDERS_ENABLED -and $env:CHATBOT_ORDERS_ENABLED -notin @('true', 'false')) {
        throw 'CHATBOT_ORDERS_ENABLED must be true or false.'
    }
    if ($env:CHATBOT_ORDERS_ENABLED -eq 'true' -and -not $enableClaude) {
        throw 'CHATBOT_ORDERS_ENABLED requires -WithClaude or CHATBOT_LLM_ENABLED=true.'
    }
    if ($enableClaude) {
        if ([string]::IsNullOrWhiteSpace($env:ANTHROPIC_API_KEY) -or
                $env:ANTHROPIC_API_KEY.Length -gt 1024 -or $env:ANTHROPIC_API_KEY -match '\s|[^\x00-\x7F]') {
            throw 'Set ANTHROPIC_API_KEY in this PowerShell process before using -WithClaude.'
        }
        if ($env:LLM_PROVIDER -and $env:LLM_PROVIDER -ne 'claude') { throw 'Only Claude is supported.' }
        if ($env:LLM_MODEL -and $env:LLM_MODEL -notmatch '^claude-[A-Za-z0-9][A-Za-z0-9._-]{0,92}$') {
            throw 'LLM_MODEL must be a Claude model identifier.'
        }
        if ($env:CHATBOT_MAX_TOOL_ROUNDS -and $env:CHATBOT_MAX_TOOL_ROUNDS -notmatch '^[1-5]$') {
            throw 'CHATBOT_MAX_TOOL_ROUNDS must be between 1 and 5.'
        }
    }
    foreach ($path in @($compose, $runScript, $stopScript,
            (Join-Path $localTools 'java.ps1'), (Join-Path $service 'requirements.txt'),
            (Join-Path $service 'alembic.ini'))) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Required project file is missing.' }
    }
    $docker = (Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    $null = Invoke-RunNative -File $docker -Arguments @('info') -TimeoutSeconds 15
    . (Join-Path $localTools 'java.ps1')
    $java = Resolve-LocalJava
    Set-RunEnvironment 'JAVA_HOME' (Split-Path (Split-Path $java -Parent) -Parent)

    $step = 'reading the existing MySQL container configuration'
    $rootPassword = Get-RunContainerRootPassword
    if ([string]::IsNullOrEmpty($rootPassword)) {
        $rootPassword = [Environment]::GetEnvironmentVariable('MYSQL_ROOT_PASSWORD', 'Process')
    }

    $step = 'stopping the previous backend'
    Write-Host 'Stopping the previous owned backend before rotating credentials...'
    & $stopScript
    if (-not $?) { throw 'Backend stop failed.' }
    $ports = @(8761, 8080, 8081, 8082, 8083, 8085, 8086, 8087, 8088, 8089, 8091, 8092)
    $stopDeadline = (Get-Date).AddSeconds(20)
    do {
        $listeners = @(Get-NetTCPConnection -LocalPort $ports -State Listen -ErrorAction SilentlyContinue)
        if ($listeners.Count -eq 0) { break }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $stopDeadline)
    if ($listeners.Count -gt 0) { throw 'Backend ports are still occupied; no other process will be killed.' }

    $step = 'starting the MySQL container'
    Write-Host 'Starting MySQL using its existing Docker configuration; no password input is needed...'
    $mysqlEnvironment = @{}
    if (-not [string]::IsNullOrEmpty($rootPassword)) {
        # Preserve an existing container's bootstrap setting when Compose starts it.
        $mysqlEnvironment.MYSQL_ROOT_PASSWORD = $rootPassword
    }
    $null = Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose, 'up', '-d', 'mysql') `
        -ExtraEnvironment $mysqlEnvironment
    $mysqlEnvironment.Clear()
    $step = 'reading MySQL credentials from Docker configuration'
    $rootPassword = Get-RunContainerRootPassword
    if ([string]::IsNullOrEmpty($rootPassword)) {
        throw 'The project MySQL container has no supported root password configuration.'
    }
    $step = 'checking MySQL host port 3307'
    $mapping = Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose, 'port', 'mysql', '3306')
    if ($mapping.Output.Trim() -notmatch ':3307$') { throw 'MySQL is not published on host port 3307.' }
    $step = 'checking MySQL root authentication and readiness'
    $deadline = (Get-Date).AddSeconds($InfrastructureTimeoutSeconds)
    do {
        $probe = Invoke-RunRootSql -Sql "SELECT 1;`n" -AllowFailure
        if ($probe.ExitCode -eq 0 -and $probe.Output.Trim() -eq '1') { break }
        if ($probe.ErrorText -match 'ERROR (1045|3118|1820)\b') { throw 'MySQL root authentication failed.' }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if ($probe.ExitCode -ne 0 -or $probe.Output.Trim() -ne '1') { throw 'MySQL readiness timed out.' }

    $step = 'creating the chatbot database and rotating dedicated accounts'
    Write-Host 'Preparing ecommerce_chatbot and rotating its migration/runtime accounts...'
    $migrationPassword = New-RunSecret
    $runtimePassword = New-RunSecret
    # With partial_revokes disabled, MySQL database grants treat underscore as a
    # wildcard even in quoted identifiers. Escape it so grants cover this DB only.
    $partialRevokes = (Invoke-RunRootSql -Sql "SELECT @@GLOBAL.partial_revokes;`n").Output.Trim()
    if ($partialRevokes -notin @('0', '1')) { throw 'Cannot establish MySQL grant semantics.' }
    $grantDatabase = if ($partialRevokes -eq '1') { 'ecommerce_chatbot' } else { 'ecommerce\_chatbot' }
    $sql = @"
SET SESSION sql_log_off = 1;
SET SESSION sql_log_bin = 0;
CREATE DATABASE IF NOT EXISTS ecommerce_chatbot CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
CREATE USER IF NOT EXISTS '$migrationUser'@'%' IDENTIFIED BY '$migrationPassword';
ALTER USER '$migrationUser'@'%' IDENTIFIED BY '$migrationPassword';
CREATE USER IF NOT EXISTS '$runtimeUser'@'%' IDENTIFIED BY '$runtimePassword';
ALTER USER '$runtimeUser'@'%' IDENTIFIED BY '$runtimePassword';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '$migrationUser'@'%';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM '$runtimeUser'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES ON ``$grantDatabase``.* TO '$migrationUser'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON ``$grantDatabase``.* TO '$runtimeUser'@'%';
SELECT COUNT(*) FROM mysql.role_edges WHERE TO_HOST='%' AND TO_USER IN ('$migrationUser','$runtimeUser');
"@
    $accounts = Invoke-RunRootSql -Sql ($sql + "`n")
    $sql = $null
    if ($accounts.Output.Trim() -ne '0') { throw 'Dedicated accounts have unexpected roles; refusing startup.' }
    $accounts = $null

    $step = 'installing chatbot dependencies'
    Write-Host 'Preparing the Python environment and installing locked runtime dependencies...'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($launcher) {
            $null = Invoke-RunNative -File $launcher.Source -Arguments @('-3', '-m', 'venv', (Join-Path $service '.venv'))
        } else {
            $launcher = Get-Command python.exe -CommandType Application -ErrorAction Stop
            $null = Invoke-RunNative -File $launcher.Source -Arguments @('-m', 'venv', (Join-Path $service '.venv'))
        }
    }
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-c',
        'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)')
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-m', 'pip', 'install',
        '--disable-pip-version-check', '--no-input', '-r', (Join-Path $service 'requirements.txt')) -TimeoutSeconds 600
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-m', 'pip', 'check')

    $gatewayToken = New-RunSecret
    $internalToken = New-RunSecret
    $runtimeEnvironment = @{
        SECURITY_GATEWAY_TOKEN=$gatewayToken; SECURITY_INTERNAL_SERVICE_TOKEN=$internalToken
        CHATBOT_DB_HOST='127.0.0.1'; CHATBOT_DB_PORT='3307'; CHATBOT_DB_NAME='ecommerce_chatbot'
        CHATBOT_DB_USER=$runtimeUser; CHATBOT_DB_PASSWORD=$runtimePassword
        CHATBOT_HOST='127.0.0.1'; CHATBOT_PORT='8092'; CHATBOT_U01_FIXTURE_ENABLED='false'
        CHATBOT_INSTANCE_ID=[guid]::NewGuid().ToString()
        EUREKA_DEFAULT_ZONE='http://127.0.0.1:8761/eureka'
        CHATBOT_DAILY_MESSAGES=[string]$DailyMessages
        CHATBOT_TURN_LEASE_SECONDS=[string]$TurnLeaseSeconds
        CHATBOT_CLEANUP_INTERVAL_SECONDS=[string]$CleanupIntervalSeconds
    }
    $migrationEnvironment = $runtimeEnvironment.Clone()
    $migrationEnvironment.CHATBOT_DB_USER = $migrationUser
    $migrationEnvironment.CHATBOT_DB_PASSWORD = $migrationPassword

    $step = 'applying Alembic head with the migration account'
    Write-Host 'Applying alembic upgrade head (U03 requires schema 002)...'
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-m', 'alembic', '-c',
        (Join-Path $service 'alembic.ini'), 'upgrade', 'head') -ExtraEnvironment $migrationEnvironment -TimeoutSeconds 300
    $migrationEnvironment.Clear()
    $migrationPassword = $null

    # Model credentials are added only after pip/migration; never sent to Docker/SQL.
    $runtimeEnvironment.CHATBOT_LLM_ENABLED = if ($enableClaude) { 'true' } else { 'false' }
    $runtimeEnvironment.CHATBOT_ORDERS_ENABLED = if ($env:CHATBOT_ORDERS_ENABLED) { $env:CHATBOT_ORDERS_ENABLED } else { 'false' }
    $runtimeEnvironment.GATEWAY_BASE_URL = 'http://127.0.0.1:8080'
    if ($enableClaude) {
        $runtimeEnvironment.ANTHROPIC_API_KEY = $env:ANTHROPIC_API_KEY
        $runtimeEnvironment.LLM_PROVIDER = 'claude'
        $runtimeEnvironment.LLM_MODEL = if ($env:LLM_MODEL) { $env:LLM_MODEL } else { 'claude-haiku-5-5' }
        $runtimeEnvironment.CHATBOT_MAX_TOOL_ROUNDS = if ($env:CHATBOT_MAX_TOOL_ROUNDS) { $env:CHATBOT_MAX_TOOL_ROUNDS } else { '5' }
    }

    $step = 'checking U03 schema and runtime permissions'
    Write-Host 'Checking U03 schema, configuration and runtime-only database grants...'
    $permissionCheck = @'
import re
from sqlalchemy import text
from chatbot_service.config import Settings
from chatbot_service.database import open_database, check_schema
try:
    Settings.from_env()
    engine = open_database()
    try:
        check_schema(engine)
        with engine.connect() as connection:
            if connection.scalar(text("SELECT CURRENT_USER()")) != "chatbot_runtime@%":
                raise ValueError()
            privileges = set()
            for (grant,) in connection.execute(text("SHOW GRANTS FOR CURRENT_USER")):
                if 'WITH GRANT OPTION' in grant:
                    raise ValueError()
                match = re.fullmatch(r"GRANT (.+) ON (.+) TO .+", grant)
                if not match:
                    raise ValueError()
                names = {name.strip() for name in match[1].split(',')}
                scope = re.sub(r'\\+_', '_', match[2].replace('`', ''))
                if scope == '*.*' and names == {'USAGE'}:
                    continue
                if scope != 'ecommerce_chatbot.*' or not names <= {'SELECT','INSERT','UPDATE','DELETE'}:
                    raise ValueError()
                privileges.update(names)
            if privileges != {'SELECT','INSERT','UPDATE','DELETE'}:
                raise ValueError()
    finally:
        engine.dispose()
except Exception:
    raise SystemExit(1) from None
'@
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-') -InputText ($permissionCheck + "`n") `
        -ExtraEnvironment $runtimeEnvironment
    $null = Invoke-RunNative -File $python -Arguments @('-B', '-m', 'chatbot_service', '--check') `
        -ExtraEnvironment $runtimeEnvironment

    $step = 'starting Kafka and Elasticsearch'
    Write-Host 'Starting Kafka and Elasticsearch required by the Java backend...'
    $null = Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose,
        'up', '-d', 'kafka', 'elasticsearch') -ExtraEnvironment @{MYSQL_ROOT_PASSWORD=$rootPassword}
    $deadline = (Get-Date).AddSeconds($InfrastructureTimeoutSeconds)
    do {
        $broker = Invoke-RunNative -File $docker -Arguments @('compose', '-f', $compose, 'exec', '-T',
            'kafka', 'kafka-broker-api-versions', '--bootstrap-server', 'kafka:29092') -TimeoutSeconds 15 -AllowFailure
        if ($broker.ExitCode -eq 0) { break }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if ($broker.ExitCode -ne 0) { throw 'Kafka readiness timed out.' }
    $null = Wait-RunHealth -Uri 'http://127.0.0.1:9200/_cluster/health' `
        -Statuses @('green', 'yellow') -Deadline (Get-Date).AddSeconds($InfrastructureTimeoutSeconds)

    $step = 'starting the Java backend and chatbot'
    foreach ($name in $runtimeEnvironment.Keys) { Set-RunEnvironment $name $runtimeEnvironment[$name] }
    Write-Host 'Starting backend with -WithChatbot -WithNotification and health checks...'
    $runArguments = @{DbHost='127.0.0.1'; DbPort=3307; DbUser='root'; DbPassword=$rootPassword
        WithChatbot=$true; WithNotification=$true; WaitForHealth=$true; SkipBuild=[bool]$SkipBuild}
    & $runScript @runArguments
    if (-not $?) { throw 'Backend startup failed.' }

    $step = 'checking all service health and Eureka registration'
    $health = [ordered]@{
        'discovery-server'=8761; 'auth-service'=8081; 'user-service'=8082; 'catalog-service'=8083
        'promotion-service'=8085; 'order-service'=8086; 'cart-service'=8087
        'notification-service'=8088; 'seller-service'=8089; 'payout-service'=8091; 'api-gateway'=8080
    }
    $deadline = (Get-Date).AddSeconds(120)
    foreach ($name in $health.Keys) {
        $null = Wait-RunHealth -Uri "http://127.0.0.1:$($health[$name])/actuator/health" -Deadline $deadline
        Write-Host "Healthy: $name"
    }
    $chatbotHealth = Wait-RunHealth -Uri 'http://127.0.0.1:8092/health/ready' -Deadline $deadline
    $expectedUnit = if ($enableClaude) { 'U05' } else { 'U03' }
    if ($chatbotHealth.unit -ne $expectedUnit) { throw 'The chatbot is not running the requested mode.' }
    $expected = @($health.Keys | Where-Object { $_ -ne 'discovery-server' } | ForEach-Object { $_.ToUpperInvariant() })
    $expected += 'CHATBOT-SERVICE'
    $registered = $false
    do {
        try {
            $registry = Invoke-RestMethod -Uri 'http://127.0.0.1:8761/eureka/apps' `
                -Headers @{Accept='application/json'} -TimeoutSec 3
            $names = @($registry.applications.application | Where-Object {
                @($_.instance | Where-Object { $_.status -eq 'UP' }).Count -gt 0
            } | ForEach-Object { $_.name })
            $registered = @($expected | Where-Object { $_ -notin $names }).Count -eq 0
        } catch {}
        if ($registered) { break }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if (-not $registered) { throw 'Required Eureka registrations did not become ready.' }
    Write-Host 'All 12 services are healthy. Waiting 35s for gateway discovery caches...'
    Start-Sleep -Seconds 35
    Write-Host "READY: backend + $expectedUnit chatbot. Gateway http://localhost:8080; chatbot http://127.0.0.1:8092"
    Write-Host 'No demo data was seeded. Frontend is started separately with npm run dev in FE/.'
} catch {
    # Do not emit native stderr, SQL, an exception dump or bound parameter values.
    Write-Error -Message "run-chatbot failed while $step. Later steps were not run; credentials were not printed." `
        -ErrorAction Continue
    exit 1
} finally {
    foreach ($name in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $savedEnvironment[$name], 'Process')
    }
    foreach ($value in @($runtimeEnvironment, $migrationEnvironment, $runArguments, $mysqlEnvironment)) {
        if ($value -is [hashtable]) { $value.Clear() }
    }
    $rootPassword = $migrationPassword = $runtimePassword = $gatewayToken = $internalToken = $sql = $null
}
