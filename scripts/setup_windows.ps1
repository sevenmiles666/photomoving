param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
Push-Location $project
try {
    & $Python -c "import sys; assert sys.version_info >= (3,12), 'Python 3.12+ required; Python 3.13 recommended'"
    if ($LASTEXITCODE -ne 0) { throw 'Choose Python 3.12 or later.' }
    if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
        & $Python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the local Python environment.' }
    }
    $environmentPython = Join-Path $project '.venv/Scripts/python.exe'
    & $environmentPython -m pip install -r requirements-model.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & $environmentPython scripts/fetch_assets.py
    if ($LASTEXITCODE -ne 0) { throw 'Model or WebView2 restore failed.' }
    & $environmentPython build.py
    if ($LASTEXITCODE -ne 0) { throw 'Native C++ build failed. Use Developer PowerShell for Visual Studio or put a C++17 compiler on PATH.' }
    & powershell -NoProfile -ExecutionPolicy Bypass -File desktop/build.ps1
    if ($LASTEXITCODE -ne 0) { throw 'Desktop host build failed.' }
    Write-Host 'Setup complete. Run Start-Windows.cmd.'
} finally {
    Pop-Location
}
