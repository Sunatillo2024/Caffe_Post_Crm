# Build the CafePOS Python sidecar (Windows PowerShell).
# Run from the repository root:  powershell -ExecutionPolicy Bypass -File scripts/build-sidecar.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$stage = Join-Path $root "desktop/src-tauri/binaries/cafepos-backend"

Write-Host "== Installing backend dependencies =="
Push-Location $backend
try {
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    Write-Host "== Building onedir sidecar with PyInstaller =="
    python -m PyInstaller cafepos-backend.spec --noconfirm
} finally {
    Pop-Location
}

Write-Host "== Staging sidecar for Tauri =="
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force (Split-Path -Parent $stage) | Out-Null
Copy-Item -Recurse -Force (Join-Path $backend "dist/cafepos-backend") $stage

$exe = Join-Path $stage "cafepos-backend.exe"
if (-not (Test-Path $exe)) { throw "Sidecar executable missing: $exe" }
Write-Host "Sidecar ready: $exe"
