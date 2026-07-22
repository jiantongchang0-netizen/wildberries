param()

$ErrorActionPreference = "Stop"
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$envPath = Join-Path $repoRoot ".env"

if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) {
    throw ".env does not exist."
}

$lines = [Collections.Generic.List[string]]::new()
[IO.File]::ReadAllLines($envPath, [Text.UTF8Encoding]::new($false)) |
    ForEach-Object { $lines.Add($_) }

foreach ($name in @("WB_PROMOTION_API_TOKEN", "WB_ANALYTICS_API_TOKEN")) {
    $matched = $false
    for ($index = 0; $index -lt $lines.Count; $index++) {
        if ($lines[$index] -match "^\s*$([Regex]::Escape($name))\s*=") {
            $lines[$index] = "$name="
            $matched = $true
            break
        }
    }
    if (-not $matched) {
        $lines.Add("$name=")
    }
}

[IO.File]::WriteAllLines($envPath, $lines, [Text.UTF8Encoding]::new($false))
Write-Output "WB_PROMOTION_API_TOKEN=not_configured (masked: ****)"
Write-Output "WB_ANALYTICS_API_TOKEN=not_configured (masked: ****)"
