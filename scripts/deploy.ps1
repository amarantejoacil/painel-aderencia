# Sobe o Painel de Aderência com Docker (PostgreSQL + API + nginx).
# Uso: .\scripts\deploy.ps1
# Opcional: .\scripts\deploy.ps1 -NoCache

param(
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

Write-Host ">> Compilando frontend..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "frontend")
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build falhou." }
} finally {
    Pop-Location
}

Push-Location $Root
try {
    $args = @("compose", "up", "-d", "--build")
    if ($NoCache) { $args += "--no-cache" }
    Write-Host ">> Docker compose..." -ForegroundColor Cyan
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose falhou." }
    Write-Host ""
    Write-Host "Interface: http://127.0.0.1:43123" -ForegroundColor Green
    Write-Host "API:       http://127.0.0.1:43124/api/health" -ForegroundColor Green
} finally {
    Pop-Location
}
