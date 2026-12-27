param([ValidateRange(1,65535)][int]$Port=8000,[string]$Python,[switch]$SkipInstall,[switch]$CheckOnly)
$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
if (!$Python) {
    $Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (!(Test-Path -LiteralPath $Python)) {
        & python -m venv .venv
        if ($LASTEXITCODE) {throw "Install Python 3.14 and check PATH."}
    }
}
if (!$SkipInstall) {
    & $Python -m pip install -r requirements.txt
    if ($LASTEXITCODE) {throw "Dependency installation failed. Check Python and network access."}
}
& $Python -m pip check
if ($LASTEXITCODE) {throw "Dependency conflict detected."}
if (!(Test-Path -LiteralPath .env) -and !$env:SECRET_KEY) {
    $key = & $Python -c "import secrets;print(secrets.token_urlsafe(48))"
    if (!$key) {throw "Cannot create session secret."}
    Set-Content -LiteralPath .env -Encoding ASCII -Value "SECRET_KEY=$key"
}
if ($CheckOnly) {return}
while (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { Write-Host "Port $Port is busy, trying the next one."; $Port++ }
Write-Host "Opening service at http://127.0.0.1:$Port"
& $Python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
if ($LASTEXITCODE) {throw "Startup failed. Check the port and environment settings."}
