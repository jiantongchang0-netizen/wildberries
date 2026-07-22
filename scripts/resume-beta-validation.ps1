param()

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
Set-Location -LiteralPath $repoRoot
$runtimeDir = Join-Path $repoRoot "runtime\validation"
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
$resultPath = Join-Path $runtimeDir "docker-resume-result.json"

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

$docker = Get-DockerCommand
if (-not $docker) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "winget is unavailable; Docker Desktop installation is blocked"
    }
    & $winget.Source install --exact --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Desktop installation failed with exit code $LASTEXITCODE"
    }
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
    $docker = Get-DockerCommand
}

if (-not $docker) {
    throw "Docker CLI was not found after installation"
}

$desktopCandidates = @(
    "E:\Docker\Desktop\Docker Desktop.exe",
    "C:\Program Files\Docker\Docker\Docker Desktop.exe"
)
$desktop = $desktopCandidates | Where-Object {
    Test-Path -LiteralPath $_ -PathType Leaf
} | Select-Object -First 1
if (-not (Get-Process "Docker Desktop" -ErrorAction SilentlyContinue)) {
    if (-not $desktop) {
        throw "Docker Desktop executable is missing"
    }
    Start-Process -FilePath $desktop -WindowStyle Hidden
}

$ready = $false
$attempts = 0
for ($attempts = 1; $attempts -le 60; $attempts++) {
    & $docker info *> $null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 5
}

$result = [ordered]@{
    checked_at = [DateTimeOffset]::Now.ToString("o")
    docker_cli = [bool]$docker
    daemon_ready = $ready
    attempts = $attempts
    compose_ready = $false
    hello_world = $false
}

if ($ready) {
    & $docker version
    if ($LASTEXITCODE -ne 0) { throw "docker version failed" }
    & $docker compose version
    if ($LASTEXITCODE -ne 0) { throw "docker compose version failed" }
    $result.compose_ready = $true
    & $docker run --rm hello-world
    if ($LASTEXITCODE -ne 0) { throw "hello-world failed" }
    $result.hello_world = $true
}

[IO.File]::WriteAllText(
    $resultPath,
    ($result | ConvertTo-Json -Depth 4),
    [Text.UTF8Encoding]::new($false)
)

if (-not $ready) {
    throw "Docker Desktop did not become ready within 5 minutes; complete any visible first-run confirmation and rerun this script"
}

Write-Output "DOCKER_DESKTOP=PASS"
Write-Output "DOCKER_DAEMON=PASS"
Write-Output "DOCKER_COMPOSE=PASS"
Write-Output "HELLO_WORLD=PASS"
