param()

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$envPath = Join-Path $repoRoot ".env"

if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) {
    throw ".env does not exist. Create the local non-Demo configuration first."
}

$gitCommand = Get-Command git -ErrorAction SilentlyContinue
$gitPath = if ($gitCommand) {
    $gitCommand.Source
}
elseif (Test-Path -LiteralPath "C:\Program Files\Git\cmd\git.exe") {
    "C:\Program Files\Git\cmd\git.exe"
}
if (-not $gitPath) {
    throw "Git is unavailable; refusing to write tokens before checking ignore rules."
}
& $gitPath -C $repoRoot check-ignore --quiet --no-index .env
if ($LASTEXITCODE -ne 0) {
    throw ".env is not ignored by Git; refusing to write tokens."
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

$promotionSecure = Read-Host "Promotion Token" -AsSecureString
$analyticsSecure = Read-Host "Analytics Token" -AsSecureString
$promotion = ConvertTo-PlainText $promotionSecure
$analytics = ConvertTo-PlainText $analyticsSecure

try {
    if ([string]::IsNullOrWhiteSpace($promotion) -or [string]::IsNullOrWhiteSpace($analytics)) {
        throw "Both Promotion and Analytics tokens are required."
    }
    if ($promotion.Contains("`r") -or $promotion.Contains("`n") -or
        $analytics.Contains("`r") -or $analytics.Contains("`n")) {
        throw "Token values cannot contain line breaks."
    }

    $lines = [Collections.Generic.List[string]]::new()
    [IO.File]::ReadAllLines($envPath, [Text.UTF8Encoding]::new($false)) |
        ForEach-Object { $lines.Add($_) }
    Set-EnvValue $lines "WB_PROMOTION_API_TOKEN" $promotion
    Set-EnvValue $lines "WB_ANALYTICS_API_TOKEN" $analytics
    [IO.File]::WriteAllLines($envPath, $lines, [Text.UTF8Encoding]::new($false))
}
finally {
    $promotion = $null
    $analytics = $null
}

Write-Output "WB_PROMOTION_API_TOKEN=configured (masked: ****)"
Write-Output "WB_ANALYTICS_API_TOKEN=configured (masked: ****)"
Write-Output ".env=gitignored"
