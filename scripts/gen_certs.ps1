# ─────────────────────────────────────────────────────────────────────────────
# gen_certs.ps1 — Generate a self-signed TLS certificate (Windows / PowerShell)
#
# Usage:
#   .\scripts\gen_certs.ps1
#   .\scripts\gen_certs.ps1 -Hostname myhost.local -Days 365
#
# Requires: OpenSSL installed and on PATH (ships with Git for Windows)
#
# ── Moving to a production certificate ───────────────────────────────────────
# See scripts/gen_certs.sh for detailed instructions on Let's Encrypt and
# commercial CA options. The process is identical; only the tooling differs.
# ─────────────────────────────────────────────────────────────────────────────

param(
    [string]$Hostname = "localhost",
    [int]$Days = 825
)

$certDir = Join-Path $PSScriptRoot "..\certs"
if (-not (Test-Path $certDir)) {
    New-Item -ItemType Directory -Path $certDir | Out-Null
}

$keyPath  = Join-Path $certDir "server.key"
$certPath = Join-Path $certDir "server.crt"

Write-Host "Generating self-signed certificate for '$Hostname' (valid $Days days)..."

$san = "subjectAltName=DNS:$Hostname,DNS:localhost,IP:127.0.0.1"

& openssl req -x509 `
    -newkey rsa:4096 `
    -keyout $keyPath `
    -out    $certPath `
    -days   $Days `
    -nodes `
    -subj   "/CN=$Hostname/O=Ardent BioClaw/C=US" `
    -addext $san

if ($LASTEXITCODE -ne 0) {
    Write-Error "OpenSSL failed. Ensure openssl is on your PATH (it ships with Git for Windows)."
    exit 1
}

Write-Host ""
Write-Host "Certificate written to:"
Write-Host "  $certPath"
Write-Host "  $keyPath"
Write-Host ""
Write-Host "NOTE: Browsers and curl will warn about this self-signed certificate."
Write-Host "Use -k / --insecure with curl, or import certs\server.crt into Windows Certificate Store."
Write-Host ""
Write-Host "To move to a production certificate, see scripts/gen_certs.sh for instructions."
