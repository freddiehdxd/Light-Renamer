$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path -LiteralPath 'node_modules\.bin\tauri.cmd')) {
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Installing dependencies failed' }
}
npm.cmd run tauri -- dev
if ($LASTEXITCODE) { throw 'Could not run Light Renamer' }
