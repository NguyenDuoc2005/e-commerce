param(
    [string]$DbHost = "localhost",
    [int]$DbPort = 3306,
    [string]$DbUser = "root",
    [string]$DbPassword = "12345678",
    [int]$MaxHeapMb = 320,
    [int]$MaxMetaspaceMb = 192,
    [switch]$WithNotification,
    [switch]$WithChatbot,
    [switch]$WaitForHealth,
    [ValidateSet('cart-service', 'seller-service')][string]$OnlyService,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$backendDir = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))


if ($WithChatbot) {
    . (Join-Path $PSScriptRoot 'chatbot-runner.ps1')
    Assert-ChatbotU01ReadyToStart
}

$repoRoot = Resolve-Path (Join-Path $backendDir "..")
$projectDir = Join-Path $repoRoot "backend-microservice"
$gradle = Join-Path $projectDir "gradlew.bat"
$logDir = Join-Path $projectDir "logs"

. (Join-Path $PSScriptRoot 'java.ps1')
$java = Resolve-LocalJava
$env:JAVA_HOME = Split-Path (Split-Path $java -Parent) -Parent
Write-Host "Using Java $(Get-JavaMajorVersion $java): $java"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$modules = @(
    "discovery-server",
    "auth-service",
    "user-service",
    "catalog-service",
    "promotion-service",
    "cart-service",
    "order-service",
    "seller-service",
    "payout-service",
    "api-gateway"
)
if ($WithNotification) {
    $modules += "notification-service"
}
if ($OnlyService) { $modules = @($OnlyService) }

if (-not $SkipBuild) {
    $bootJarTasks = $modules | ForEach-Object { ":${_}:bootJar" }
    Write-Host "Building service boot jars sequentially..."
    & $gradle -p $projectDir @bootJarTasks "--no-daemon" "--max-workers=1"
    if ($LASTEXITCODE -ne 0) {
        throw "Backend bootJar build failed with exit code $LASTEXITCODE"
    }
} else {
    Write-Host "Using boot jars built by the calling Gradle task."
}

function Start-ServiceProcess {
    param(
        [string]$Name,
        [string]$Module,
        [hashtable]$Env = @{}
    )

    $outLogFile = Join-Path $logDir "$Name.out.log"
    $errorLogFile = Join-Path $logDir "$Name.err.log"
    $pidFile = Join-Path $logDir "$Name.pid"
    $jar = Get-ChildItem -Path (Join-Path $projectDir "$Module\build\libs") -Filter "$Module-*.jar" -File |
        Where-Object { $_.Name -notlike "*-plain.jar" } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $jar) {
        throw "Cannot find executable jar for $Module"
    }
    # Credentials stay in the child environment, never a generated *.run.cmd.
    $childEnvironment = @{EUREKA_DEFAULT_ZONE='http://localhost:8761/eureka';SPRING_PROFILES_ACTIVE='local'}
    foreach ($entry in $Env.GetEnumerator()) { $childEnvironment[$entry.Key] = [string]$entry.Value }
    foreach ($key in @('ANTHROPIC_API_KEY','OPENAI_API_KEY','CHATBOT_DB_PASSWORD','DEMO_MYSQL_PASSWORD')) {
        if (-not $childEnvironment.ContainsKey($key)) { $childEnvironment[$key] = $null }
    }
    $previousEnvironment = @{}
    try {
        foreach ($key in $childEnvironment.Keys) {
            $previousEnvironment[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
            [Environment]::SetEnvironmentVariable($key, $childEnvironment[$key], 'Process')
        }
        $process = Start-Process -FilePath $java -WindowStyle Hidden -PassThru `
            -WorkingDirectory $repoRoot -RedirectStandardOutput $outLogFile -RedirectStandardError $errorLogFile `
            -ArgumentList @('-Xms64m', "-Xmx$($MaxHeapMb)m", "-XX:MaxMetaspaceSize=$($MaxMetaspaceMb)m", '-jar', "`"$($jar.FullName)`"")
    } finally {
        foreach ($key in $previousEnvironment.Keys) {
            [Environment]::SetEnvironmentVariable($key, $previousEnvironment[$key], 'Process')
        }
    }

    Set-Content -Path $pidFile -Value $process.Id
    Write-Host "Started $Name, pid: $($process.Id), log: $outLogFile"
    if ($WaitForHealth) {
        $ports = @{'discovery-server'=8761;'auth-service'=8081;'user-service'=8082;
            'catalog-service'=8083;'promotion-service'=8085;'cart-service'=8087;
            'order-service'=8086;'seller-service'=8089;'payout-service'=8091;
            'notification-service'=8088;'api-gateway'=8080}
        $deadline = (Get-Date).AddSeconds(240)
        do {
            $process.Refresh()
            if ($process.HasExited) { throw "$Name exited before readiness. See $outLogFile" }
            try {
                $health = Invoke-RestMethod -Uri "http://127.0.0.1:$($ports[$Name])/actuator/health" -TimeoutSec 3
                if ($health.status -eq 'UP') { Write-Host "$Name ready"; return }
            } catch {}
            Start-Sleep -Seconds 1
        } while ((Get-Date) -lt $deadline)
        throw "$Name readiness timed out. See $outLogFile"
    }
}

# The explicit local profile provides shared, non-production service credentials.
# A developer may still override either value in the parent process environment.
$securityEnv = @{ CHATBOT_ENABLED = 'false' }

$jdbcOptions = "createDatabaseIfNotExist=true&useSSL=false&allowPublicKeyRetrieval=true"
$authJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_auth`?$jdbcOptions"
$userJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_user`?$jdbcOptions"
$catalogJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_catalog`?$jdbcOptions"
$promotionJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_promotion`?$jdbcOptions"
$cartJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_cart`?$jdbcOptions"
$orderJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_order`?$jdbcOptions"
$sellerJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_seller`?$jdbcOptions"
$payoutJdbc = "jdbc:mysql://$DbHost`:$DbPort/ecommerce_payout`?$jdbcOptions"
$dbEnv = @{
    AUTH_DATASOURCE_URL = $authJdbc
    AUTH_DATASOURCE_USERNAME = $DbUser
    AUTH_DATASOURCE_PASSWORD = $DbPassword
    USER_DATASOURCE_URL = $userJdbc
    USER_DATASOURCE_USERNAME = $DbUser
    USER_DATASOURCE_PASSWORD = $DbPassword
    CATALOG_DATASOURCE_URL = $catalogJdbc
    CATALOG_DATASOURCE_USERNAME = $DbUser
    CATALOG_DATASOURCE_PASSWORD = $DbPassword
    PROMOTION_DATASOURCE_URL = $promotionJdbc
    PROMOTION_DATASOURCE_USERNAME = $DbUser
    PROMOTION_DATASOURCE_PASSWORD = $DbPassword
    CART_DATASOURCE_URL = $cartJdbc
    CART_DATASOURCE_USERNAME = $DbUser
    CART_DATASOURCE_PASSWORD = $DbPassword
    ORDER_DATASOURCE_URL = $orderJdbc
    ORDER_DATASOURCE_USERNAME = $DbUser
    ORDER_DATASOURCE_PASSWORD = $DbPassword
    SELLER_DATASOURCE_URL = $sellerJdbc
    SELLER_DATASOURCE_USERNAME = $DbUser
    SELLER_DATASOURCE_PASSWORD = $DbPassword
    PAYOUT_DATASOURCE_URL = $payoutJdbc
    PAYOUT_DATASOURCE_USERNAME = $DbUser
    PAYOUT_DATASOURCE_PASSWORD = $DbPassword
}

if ($OnlyService) {
    Start-ServiceProcess $OnlyService $OnlyService $dbEnv
    return
}

Start-ServiceProcess "discovery-server" "discovery-server"
if (-not $WaitForHealth) { Start-Sleep -Seconds 12 }

Start-ServiceProcess "auth-service" "auth-service" $dbEnv
Start-ServiceProcess "user-service" "user-service" $dbEnv
Start-ServiceProcess "catalog-service" "catalog-service" $dbEnv
Start-ServiceProcess "promotion-service" "promotion-service" $dbEnv
Start-ServiceProcess "cart-service" "cart-service" $dbEnv
Start-ServiceProcess "order-service" "order-service" $dbEnv
Start-ServiceProcess "seller-service" "seller-service" $dbEnv
Start-ServiceProcess "payout-service" "payout-service" $dbEnv

if ($WithNotification) {
    Start-ServiceProcess "notification-service" "notification-service" @{
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
    }
}

if (-not $WaitForHealth) { Start-Sleep -Seconds 18 }
if ($WithChatbot) {
    Start-ChatbotU01Process
    $securityEnv.CHATBOT_ENABLED = 'true'
}
Start-ServiceProcess "api-gateway" "api-gateway" $securityEnv

Write-Host ""
Write-Host "Backend microservice startup requested."
Write-Host "Gateway: http://localhost:8080"
Write-Host "Eureka:  http://localhost:8761"
Write-Host "Logs:    $logDir"
Write-Host "Stop command: powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 stop"
