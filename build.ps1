$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath failed with exit code $LASTEXITCODE"
    }
}

$outputExe = Join-Path $PSScriptRoot "dist\LightRenamer\LightRenamer.exe"
if (Get-Process -Name "LightRenamer" -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $outputExe }) {
    throw "Close the running copy of Light Renamer before rebuilding it."
}

if (-not (Test-Path ".venv")) {
    Invoke-Checked -FilePath "python" -Arguments @("-m", "venv", ".venv")
}

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Invoke-Checked -FilePath $python -Arguments @("-m", "pip", "install", "--upgrade", "pip")
Invoke-Checked -FilePath $python -Arguments @("-m", "pip", "install", "-r", "requirements.txt")
Invoke-Checked -FilePath $python -Arguments @("-m", "pip", "install", "pyinstaller")

$pyInstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--windowed",
    "--collect-data",
    "customtkinter",
    "--collect-all",
    "tkinterdnd2",
    "--name",
    "LightRenamer"
)

if (Test-Path "backup.lrpreset") {
    $pyInstallerArgs += @("--add-data", "backup.lrpreset;.")
}

$pyInstallerArgs += "light_renamer\app.py"

Invoke-Checked -FilePath $python -Arguments (@("-m", "PyInstaller") + $pyInstallerArgs)

Write-Host ""
Write-Host "Built: $PSScriptRoot\dist\LightRenamer\LightRenamer.exe"
