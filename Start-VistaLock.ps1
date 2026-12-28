# Local launcher for Docker Desktop on Windows.
param([switch]$Rebuild)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath .env)) {
        Copy-Item -LiteralPath .env.example -Destination .env
    }
    docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        docker desktop start
        if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and try again.' }
    }
    $options = @('up', '-d', '--wait')
    if ($Rebuild) { $options += '--build' }
    docker compose @options
    if ($LASTEXITCODE -ne 0) { throw 'Startup failed. Run docker compose logs --tail 60 to inspect the services.' }
    $health = Invoke-RestMethod -Uri 'http://127.0.0.1:5173/api/health' -TimeoutSec 10
    if ($health.status -ne 'ok') { throw 'The dashboard cannot reach the API.' }
    Write-Host 'VistaLock is ready at http://localhost:5173'
} finally {
    Pop-Location
}
