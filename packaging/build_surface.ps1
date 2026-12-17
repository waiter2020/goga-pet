#Requires -Version 5.1
# Build the standalone Windows x64 software renderer with the static MSVC CRT.
[CmdletBinding()]
param([string]$VcVars64)
$ErrorActionPreference = 'Stop'
if (-not $VcVars64) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Test-Path -LiteralPath $vswhere)) { throw 'Pass -VcVars64 <path to vcvars64.bat>.' }
    $vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $vs) { throw 'MSVC x64 build tools not found.' }
    $VcVars64 = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'
}
$VcVars64 = (Resolve-Path -LiteralPath $VcVars64).ProviderPath
$out = Join-Path (Split-Path $PSScriptRoot -Parent) '_build-private'
New-Item -ItemType Directory -Force -Path $out | Out-Null
Push-Location -LiteralPath $out
try {
    $compile = 'call "{0}" >nul && cl.exe /nologo /std:c++17 /EHsc /O2 /MT /W4 /LD /utf-8 /Fe:GogaSurface.dll ..\native\surface.cpp /link /INCREMENTAL:NO' -f $VcVars64
    & $env:ComSpec /d /c $compile
    if ($LASTEXITCODE -ne 0) { throw "Surface renderer compilation failed ($LASTEXITCODE)." }
    Write-Host "Built $out\GogaSurface.dll"
} finally {
    Pop-Location
}
