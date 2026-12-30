[CmdletBinding()]
param(
    [string]$DatabaseUrl = "sqlite:///data/fcip_pilot.db",
    [string]$AlertPath = "configs/pilot-alert.json"
)

$ErrorActionPreference = "Stop"

if ($DatabaseUrl -notlike "sqlite:///*") {
    throw "bootstrap-pilot.ps1 only creates SQLite pilot stores. Pass a sqlite:/// URL."
}

if (-not (Test-Path -LiteralPath $AlertPath -PathType Leaf)) {
    throw "Alert fixture not found: $AlertPath"
}

$databaseUriPath = $DatabaseUrl.Substring("sqlite:///".Length)
if ($databaseUriPath.StartsWith("/")) {
    $databasePath = [System.IO.Path]::GetFullPath($databaseUriPath)
} else {
    $databasePath = Join-Path (Get-Location) ($databaseUriPath -replace "/", "\")
}
if (Test-Path -LiteralPath $databasePath) {
    throw "Refusing to overwrite an existing database: $databasePath"
}

$parent = Split-Path -Parent $databasePath
if ($parent) {
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
}

uv run fincrime import-source-alert --input $AlertPath --database-url $DatabaseUrl
if ($LASTEXITCODE) {
    throw "Pilot alert import failed"
}

Write-Output "Created pilot database at $databasePath"
Write-Output "Start the API with DATABASE_URL=$DatabaseUrl and open http://127.0.0.1:8000/"
