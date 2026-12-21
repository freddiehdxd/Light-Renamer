param([switch]$PackageOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not $PackageOnly) {
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Installing dependencies failed' }
    cargo test --release --locked --manifest-path src-tauri/Cargo.toml
    if ($LASTEXITCODE) { throw 'Native tests failed' }
    npm.cmd run tauri -- build -- --locked
    if ($LASTEXITCODE) { throw 'Tauri build failed' }
}
$version = (Get-Content -Raw -LiteralPath 'src-tauri\tauri.conf.json' | ConvertFrom-Json).version
$release = 'src-tauri\target\release'
$destination = Join-Path $PSScriptRoot "dist\v$version"
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Copy-Item -LiteralPath "$release\light-renamer.exe" -Destination "$destination\LightRenamer.exe"
Copy-Item -LiteralPath "$release\bundle\nsis\Light Renamer_${version}_x64-setup.exe" -Destination "$destination\LightRenamer-Setup-x64.exe"
# Explicit list to keep local presets and test data out of the release.
Compress-Archive -LiteralPath "$destination\LightRenamer.exe", 'examples\kyoto-photos.lrpreset' -DestinationPath "$destination\LightRenamer-Windows-x64.zip" -Force
Get-ChildItem -LiteralPath $destination | Select-Object Name, Length
