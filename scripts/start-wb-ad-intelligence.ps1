param(
    [switch]$NoBrowser,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$composeFile = Join-Path $repoRoot "docker-compose.yml"
$envFile = Join-Path $repoRoot ".env"

function Get-DockerCommand {
    $command = Get-Command docker -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }
    foreach ($candidate in @(
        "E:\Docker\Desktop\resources\bin\docker.exe",
        "C:\Program Files\Docker\Docker\resources\bin\docker.exe",
        "C:\ProgramData\DockerDesktop\version-bin\docker.exe"
    )) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return $candidate
        }
    }
    return $null
}

function Start-DockerDesktop {
    $desktop = @(
        "E:\Docker\Desktop\Docker Desktop.exe",
        "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    ) | Where-Object {
        Test-Path -LiteralPath $_ -PathType Leaf
    } | Select-Object -First 1

    if (-not $desktop) {
        throw "Docker Desktop executable was not found."
    }
    if (-not (Get-Process "Docker Desktop" -ErrorAction SilentlyContinue)) {
        Start-Process -FilePath $desktop -WindowStyle Hidden
    }
}

function Wait-For-Docker {
    param([string]$Docker)

    for ($attempt = 1; $attempt -le 90; $attempt++) {
        & $Docker info *> $null
        if ($LASTEXITCODE -eq 0) {
            return
        }
        if ($attempt % 10 -eq 0) {
            Write-Host "Waiting for Docker Engine... ($attempt/90)"
        }
        Start-Sleep -Seconds 3
    }
    throw "Docker Engine did not become ready within 270 seconds."
}

function Wait-For-Services {
    param([string]$Docker)

    $services = @("db", "backend", "frontend")
    for ($attempt = 1; $attempt -le 120; $attempt++) {
        $states = @{}
        foreach ($service in $services) {
            $containerId = & $Docker compose -f $composeFile ps -q $service
            $states[$service] = if ($containerId) {
                & $Docker inspect --format "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" $containerId
            }
            else {
                "missing"
            }
        }
        if ($services | Where-Object { $states[$_] -ne "healthy" }) {
            if ($attempt % 10 -eq 0) {
                Write-Host (
                    "Waiting for services... db={0}, backend={1}, frontend={2}" -f
                    $states["db"], $states["backend"], $states["frontend"]
                )
            }
            Start-Sleep -Seconds 3
            continue
        }
        return
    }
    & $Docker compose -f $composeFile ps
    throw "Services did not become healthy within 360 seconds."
}

try {
    if (-not (Test-Path -LiteralPath $composeFile -PathType Leaf)) {
        throw "docker-compose.yml is missing."
    }
    if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
        throw ".env is missing."
    }

    Set-Location -LiteralPath $repoRoot
    $docker = Get-DockerCommand
    if (-not $docker) {
        throw "Docker CLI is not installed."
    }
    $dockerDirectory = Split-Path -Parent $docker
    $env:Path = "$dockerDirectory;$env:Path"

    & $docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Starting Docker Desktop..."
        Start-DockerDesktop
        Wait-For-Docker $docker
    }

    Write-Host "Starting WB Ad Intelligence..."
    & $docker compose -f $composeFile up -d
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose up failed."
    }
    Wait-For-Services $docker

    $backend = Invoke-WebRequest -UseBasicParsing `
        -Uri "http://localhost:8000/api/v1/system/health" -TimeoutSec 30
    $frontend = Invoke-WebRequest -UseBasicParsing `
        -Uri "http://localhost:3000" -MaximumRedirection 5 -TimeoutSec 30
    if ($backend.StatusCode -ne 200 -or $frontend.StatusCode -ne 200) {
        throw "HTTP health verification failed."
    }

    Write-Host "WB Ad Intelligence is ready." -ForegroundColor Green
    Write-Host "Frontend: http://localhost:3000"
    Write-Host "Backend:  http://localhost:8000/api/v1/system/health"
    if (-not $NoBrowser) {
        Start-Process "http://localhost:3000"
    }
}
catch {
    Write-Host "Startup failed: $($_.Exception.Message)" -ForegroundColor Red
    if (-not $NonInteractive) {
        Read-Host "Press Enter to close"
    }
    exit 1
}
