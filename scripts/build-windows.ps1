# Build CafePOS-Setup.exe on Windows 10/11 x64.
# Prerequisites: Python 3.11 x64, Node.js 20+, Rust stable (MSVC), Visual Studio
# Build Tools with "Desktop development with C++", WebView2 runtime.
# Run from the repository root: powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot "build-sidecar.ps1")

Write-Host "== Installing frontend dependencies =="
Push-Location (Join-Path $root "desktop")
try {
    npm ci
    Write-Host "== Building NSIS installer with Tauri =="
    npm run tauri build
} finally {
    Pop-Location
}

$bundleDir = Join-Path $root "desktop/src-tauri/target/release/bundle/nsis"
$installer = Get-ChildItem $bundleDir -Filter "*.exe" | Select-Object -First 1
if (-not $installer) { throw "NSIS installer was not produced in $bundleDir" }

$output = Join-Path $root "CafePOS-Setup.exe"
Copy-Item $installer.FullName $output -Force
Write-Host "Installer ready: $output"
