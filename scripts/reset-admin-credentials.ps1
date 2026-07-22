param()

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$envPath = Join-Path $repoRoot ".env"
$composeFile = Join-Path $repoRoot "docker-compose.yml"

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

function ConvertTo-PlainText {
    param([Security.SecureString]$SecureValue)

    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

function ConvertTo-DotEnvLiteral {
    param([string]$Value)

    $escaped = $Value.Replace("\", "\\").Replace("'", "\'")
    return "'$escaped'"
}

function Set-EnvValue {
    param(
        [Collections.Generic.List[string]]$Lines,
        [string]$Name,
        [string]$Value
    )

    $matched = $false
    for ($index = 0; $index -lt $Lines.Count; $index++) {
        if ($Lines[$index] -match "^\s*$([Regex]::Escape($Name))\s*=") {
            $Lines[$index] = "$Name=$Value"
            $matched = $true
            break
        }
    }
    if (-not $matched) {
        $Lines.Add("$Name=$Value")
    }
}

try {
    if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) {
        throw ".env does not exist."
    }
    $gitPath = if (Get-Command git -ErrorAction SilentlyContinue) {
        (Get-Command git).Source
    }
    elseif (Test-Path -LiteralPath "C:\Program Files\Git\cmd\git.exe") {
        "C:\Program Files\Git\cmd\git.exe"
    }
    else {
        $null
    }
    if (-not $gitPath) {
        throw "Git is unavailable; refusing to update credentials before checking ignore rules."
    }
    & $gitPath -C $repoRoot check-ignore --quiet --no-index .env
    if ($LASTEXITCODE -ne 0) {
        throw ".env is not ignored by Git; refusing to update credentials."
    }

    $username = (Read-Host "New administrator username").Trim()
    if ($username -notmatch "^[A-Za-z0-9_.-]{3,64}$" -or $username -eq "admin") {
        throw "Username must be 3-64 letters, digits, dots, underscores or hyphens, and cannot be admin."
    }

    $passwordSecure = Read-Host "New administrator password (12+ characters)" -AsSecureString
    $confirmationSecure = Read-Host "Confirm the new password" -AsSecureString
    $password = ConvertTo-PlainText $passwordSecure
    $confirmation = ConvertTo-PlainText $confirmationSecure
    try {
        if ($password -cne $confirmation) {
            throw "The two passwords do not match."
        }
        if ($password.Length -lt 12 -or $password -eq "demo-admin") {
            throw "Password must contain at least 12 characters and cannot be the Demo password."
        }
        if ($password.Contains("`r") -or $password.Contains("`n") -or $password.Contains([char]0)) {
            throw "Password cannot contain line breaks or null characters."
        }

        $lines = [Collections.Generic.List[string]]::new()
        [IO.File]::ReadAllLines($envPath, [Text.UTF8Encoding]::new($false)) |
            ForEach-Object { $lines.Add($_) }
        Set-EnvValue $lines "ADMIN_USERNAME" (ConvertTo-DotEnvLiteral $username)
        Set-EnvValue $lines "ADMIN_PASSWORD" (ConvertTo-DotEnvLiteral $password)
        [IO.File]::WriteAllLines($envPath, $lines, [Text.UTF8Encoding]::new($false))

        $docker = Get-DockerCommand
        if (-not $docker) {
            throw "Docker CLI is unavailable. Credentials were saved, but backend restart is required."
        }
        $env:Path = "$(Split-Path -Parent $docker);$env:Path"
        Set-Location -LiteralPath $repoRoot
        & $docker compose -f $composeFile up -d --force-recreate backend
        if ($LASTEXITCODE -ne 0) {
            throw "Backend recreation failed. Credentials were saved."
        }

        $healthy = $false
        for ($attempt = 1; $attempt -le 120; $attempt++) {
            $containerId = & $docker compose -f $composeFile ps -q backend
            $state = if ($containerId) {
                & $docker inspect --format "{{.State.Health.Status}}" $containerId
            }
            else {
                "missing"
            }
            if ($state -eq "healthy") {
                $healthy = $true
                break
            }
            Start-Sleep -Seconds 3
        }
        if (-not $healthy) {
            throw "Backend did not become healthy. Credentials were saved."
        }

        $body = @{username = $username; password = $password} | ConvertTo-Json -Compress
        $login = Invoke-WebRequest -UseBasicParsing -Method Post `
            -Uri "http://localhost:8000/api/v1/auth/login" `
            -ContentType "application/json" -Body $body -TimeoutSec 30
        if ($login.StatusCode -ne 200) {
            throw "New credential verification failed."
        }
    }
    finally {
        $password = $null
        $confirmation = $null
    }

    Write-Host "Administrator credentials updated and verified." -ForegroundColor Green
    Write-Host "ADMIN_USERNAME=configured"
    Write-Host "ADMIN_PASSWORD=configured (masked: ****)"
}
catch {
    Write-Host "Reset failed: $($_.Exception.Message)" -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

Read-Host "Press Enter to close"
