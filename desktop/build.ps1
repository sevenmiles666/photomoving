param()
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if (-not (Test-Path -LiteralPath $compiler)) {
        throw 'Build requires Windows x64 with .NET Framework 4.x.'
    }
    foreach ($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')) {
        if (-not (Test-Path -LiteralPath $name)) {
            throw ('Missing dependency: ' + $name + '. Restore the included Microsoft.Web.WebView2 1.0.4370.26 files.')
        }
    }
    & $compiler /nologo /target:winexe /platform:x64 /optimize+ /out:SceneWindow.exe /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll SceneWindow.cs
    if ($LASTEXITCODE -ne 0) { throw 'Native desktop host build failed.' }
} finally {
    Pop-Location
}