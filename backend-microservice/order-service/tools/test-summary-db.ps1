<#
.SYNOPSIS
Run U06A acceptance against an owned, disposable MySQL container. Never uses project DB.
.NOTES
Requires a cached mysql:8.4 image and cached Gradle test dependencies. No image pull,
project stack startup, permanent fixture tables, saved credentials or API calls.
#>
[CmdletBinding()]
param([ValidateRange(30, 300)][int]$TimeoutSeconds = 120)
$ErrorActionPreference = 'Stop'
$backend = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$docker = (Get-Command docker.exe -ErrorAction Stop).Source
$suffix = [guid]::NewGuid().ToString('N')
$container = 'ecommerce-u06a-test-' + $suffix
$database = 'u06a_test_' + $suffix
$created = $false
$saved = @{}
$step = 'checking cached test infrastructure'

function Set-TestEnvironment([string]$Name, [AllowNull()][string]$Value) {
    if (-not $saved.ContainsKey($Name)) {
        $saved[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process')
    }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'Process')
}

try {
    $null = & $docker image inspect mysql:8.4 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Cached mysql:8.4 image is required.' }
    . (Join-Path $backend 'tools\local\java.ps1')
    $java = Resolve-LocalJava
    Set-TestEnvironment 'JAVA_HOME' (Split-Path (Split-Path $java -Parent) -Parent)
    Set-TestEnvironment 'PATH' ((Split-Path $java -Parent) + ';' + $env:PATH)
    $bytes = New-Object byte[] 32
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($bytes) } finally { $random.Dispose() }
    $password = [Convert]::ToBase64String($bytes)
    Set-TestEnvironment 'MYSQL_ROOT_PASSWORD' $password
    Set-TestEnvironment 'MYSQL_DATABASE' $database
    Set-TestEnvironment 'MYSQL_ROOT_HOST' '%'
    Set-TestEnvironment 'MYSQL_PWD' $password
    # Credentials are environment values, never command arguments or generated files.
    $step = 'starting the isolated test MySQL'
    $null = & $docker run --pull never --detach --rm --name $container --label "ecommerce.u06a-test=$suffix" `
        --env MYSQL_ROOT_PASSWORD --env MYSQL_DATABASE --env MYSQL_ROOT_HOST `
        --publish '127.0.0.1::3306' --tmpfs /var/lib/mysql:rw --log-driver none mysql:8.4
    if ($LASTEXITCODE -ne 0) { throw 'Test container failed to start.' }
    $created = $true
    $binding = (& $docker port $container 3306/tcp | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $binding -notmatch '^127\.0\.0\.1:([0-9]+)$') {
        throw 'Unexpected test port binding.'
    }
    $port = $Matches[1]
    $step = 'waiting for isolated MySQL'
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $previousErrorAction = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $probe = & $docker exec --env MYSQL_PWD $container mysql --user=root --batch --skip-column-names `
                --execute 'SELECT 1' 2>$null
            $probeExit = $LASTEXITCODE
        } finally { $ErrorActionPreference = $previousErrorAction }
        if ($probeExit -eq 0 -and "$probe".Trim() -eq '1') { break }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    if ($probeExit -ne 0 -or "$probe".Trim() -ne '1') { throw 'Test MySQL readiness timeout.' }
    Set-TestEnvironment 'ORDER_SUMMARY_TEST_URL' "jdbc:mysql://127.0.0.1:${port}/${database}?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC"
    Set-TestEnvironment 'ORDER_SUMMARY_TEST_PASSWORD' $password
    $step = 'running order acceptance tests'
    Write-Host 'Running order tests with isolated MySQL and connection-local temporary fixtures...'
    & (Join-Path $backend 'gradlew.bat') -p $backend :order-service:test --no-daemon --offline --max-workers=1 --rerun-tasks
    if ($LASTEXITCODE -ne 0) { throw 'Order tests failed.' }
    Write-Host 'U06A MySQL acceptance passed. Project databases were not used.'
} catch {
    Write-Error "U06A DB test failed while $step. Credentials were not printed." -ErrorAction Continue
    exit 1
} finally {
    try {
        if ($created) {
            $ErrorActionPreference = 'Continue'
            $labelJson = (& $docker inspect --format '{{json .Config.Labels}}' $container 2>$null | Out-String).Trim()
            $labelExit = $LASTEXITCODE
            if ($labelExit -eq 0 -and ($labelJson | ConvertFrom-Json).'ecommerce.u06a-test' -eq $suffix) {
                $null = & $docker rm --force $container 2>$null
            }
        }
    } finally {
        foreach ($name in $saved.Keys) {
            [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
        }
        $password = $bytes = $probe = $null
    }
}
