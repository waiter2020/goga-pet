#Requires -Version 5.1
<#
.SYNOPSIS
    Build 阿缘桌宠 into a portable folder (and optional zip) with PyInstaller.

.DESCRIPTION
    Produces dist\阿缘桌宠\阿缘桌宠.exe and dist\AyuanPet-Windows-Portable.zip.

    The script verifies the produced bundle before finishing: assets, Qt platform
    plugin and VC++ runtime must all be present, and the packaged exe has to pass
    `--check` and `--selftest`. A build that cannot actually start is a build
    failure here, instead of a "missing environment" report from a user later.

.PARAMETER Version
    Informational version stamp (also used by CI / the installer).

.PARAMETER Python
    Python launcher to use. Defaults to "python" (works inside an activated venv).

.PARAMETER PrivateSkinDir
    Directory containing the finished blossom clips and surface.bin. Compiles
    the native renderer and creates the private installer under dist-private.

.PARAMETER WardrobeDir
    With -PrivateSkinDir, replace all six stock skins with finished portrait
    skins from this directory. Each subdirectory must match its skin ID.

.PARAMETER IsccPath
    Path to the Inno Setup compiler for private builds (auto-detected if omitted).

.PARAMETER SkipZip
    Do not create the portable zip.

.PARAMETER SkipSmokeTest
    Skip launching the packaged exe (use on machines without an interactive desktop).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Version 1.0.0
#>
[CmdletBinding()]
param(
    [string]$Version = "",
    [string]$Python = "python",
    [string]$PrivateSkinDir,
    [string]$IsccPath,
    [switch]$SkipZip,
    [switch]$SkipSmokeTest,
    [string]$WardrobeDir
)

$ErrorActionPreference = "Stop"

# Python 自检输出是 UTF-8；PS 5.1 默认按 cp936 解码，会把中文日志变成乱码。
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $env:PYTHONIOENCODING = "utf-8"
    $env:PYTHONUTF8 = "1"
}
catch { }

$AppName = "阿缘桌宠"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Entry = Join-Path $RepoRoot "main.py"
$AssetsDir = Join-Path $RepoRoot "assets"
$IconPath = Join-Path $AssetsDir "app_icon.ico"
$privateBuild = $PSBoundParameters.ContainsKey("PrivateSkinDir")
$wardrobeBuild = $PSBoundParameters.ContainsKey("WardrobeDir")
$suffix = if ($privateBuild) { "-private" } else { "" }
$BuildDir = Join-Path $RepoRoot "_build$suffix"
$DistRoot = Join-Path $RepoRoot "dist$suffix"
$AppOutDir = Join-Path $DistRoot $AppName
$ExePath = Join-Path $AppOutDir "$AppName.exe"
$ZipPath = Join-Path $DistRoot "AyuanPet-Windows-Portable.zip"

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Fail([string]$Message) {
    throw $Message
}

function Assert-PrivateSkinMeta([string]$Directory, [string]$Id) {
    $path = Join-Path $Directory "meta.json"
    $meta = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($meta -isnot [pscustomobject] -or $meta.id -isnot [string] -or $meta.id -cne $Id) {
        Fail "Expected skin id '$Id' in $path."
    }
    # The original 1.8 blossom predates the wardrobe rig marker.
    if ($Id -ne "blossom" -and ($meta.portrait_rig -isnot [string] -or $meta.portrait_rig -cne "blossom-v6")) {
        Fail "Expected portrait_rig 'blossom-v6' in $path."
    }
    # A 1.3 skin also decodes successfully but has a baked-in rightward gaze.
    foreach ($field in "blink_start", "wake_start") {
        if (($meta.$field -isnot [int] -and $meta.$field -isnot [long]) -or $meta.$field -le 0) {
            Fail "Missing or invalid $field in $path. Use the updated motion assets."
        }
    }
}

function Assert-SkinResource([string]$Path) {
    # A renamed source photo must never enter a build, even with -SkipSmokeTest.
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($Path))
    try { $header = [Text.Encoding]::ASCII.GetString($reader.ReadBytes(12)) }
    finally { $reader.Dispose() }
    if ($Path.EndsWith(".webp")) {
        if ($header -cnotmatch '(?s)^RIFF....WEBP') { Fail "Expected a WebP clip: $Path" }
    } elseif (-not $header.StartsWith("GS01")) {
        Fail "Expected a portrait surface: $Path"
    }
}

# ---------------------------------------------------------------- preflight ---
if (-not (Test-Path $Entry)) { Fail "main.py not found at $Entry (run this from a full clone)." }
if (-not (Test-Path $AssetsDir)) { Fail "assets/ not found at $AssetsDir (run this from a full clone)." }
if (-not (Test-Path $IconPath)) { Fail "icon not found at $IconPath" }

if ($wardrobeBuild) {
    if (-not $privateBuild) { Fail "-WardrobeDir requires -PrivateSkinDir <blossom>." }
    if (-not $WardrobeDir -or -not (Test-Path -LiteralPath $WardrobeDir -PathType Container)) {
        Fail "Expected a parent directory containing six completed portrait skins: $WardrobeDir"
    }
    $WardrobeDir = (Resolve-Path -LiteralPath $WardrobeDir).ProviderPath
}
if ($privateBuild) {
    if (-not $PrivateSkinDir -or -not (Test-Path -LiteralPath $PrivateSkinDir -PathType Container)) {
        Fail "Expected a finished blossom skin directory: $PrivateSkinDir"
    }
    $PrivateSkinDir = (Resolve-Path -LiteralPath $PrivateSkinDir).ProviderPath
}

# Explicit source per destination. Never pass a whole directory of private
# artwork to PyInstaller, or fall back to stock files for an incomplete outfit.
$assets = [ordered]@{ "app_icon.ico" = $IconPath }
$skinsDir = Join-Path $AssetsDir "skins"
$nightFiles = @("offwork.webp", "offwork_sleep.webp")
if ($wardrobeBuild) {
    $skinsDir = $WardrobeDir
} else {
    foreach ($name in $nightFiles) { $assets[$name] = Join-Path $AssetsDir $name }
}
$skinNames = @("piggy", "bear", "christmas", "christmas_sweater", "suit", "goga_king")
if ($privateBuild) { $skinNames += "blossom" }
foreach ($skin in $skinNames) {
    $files = @("meta.json", "poster.webp", "idle.webp", "typing.webp", "mouse.webp", "slam.webp")
    $source = if ($skin -eq "blossom") { $PrivateSkinDir } else { Join-Path $skinsDir $skin }
    if ($wardrobeBuild -or $skin -eq "blossom") {
        if ($source.StartsWith("$AppOutDir\", [StringComparison]::OrdinalIgnoreCase)) {
            Fail "Move the source skin outside the build output before rebuilding: $source"
        }
        Assert-PrivateSkinMeta $source $skin
        $files += $nightFiles + "surface.bin"
    }
    foreach ($name in $files) {
        $file = Join-Path $source $name
        if (-not (Test-Path -LiteralPath $file -PathType Leaf) -or (Get-Item -LiteralPath $file).Length -eq 0) {
            Fail "Missing or empty skin file: $file"
        }
        if ($wardrobeBuild -and $name -ne "meta.json") { Assert-SkinResource $file }
        $assets["skins\$skin\$name"] = $file
    }
}

if ($privateBuild) {
    if (-not $IsccPath) {
        $IsccPath = @(
            (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
    }
    if (-not $IsccPath -or -not (Test-Path -LiteralPath $IsccPath -PathType Leaf)) {
        Fail "Inno Setup compiler not found. Specify -IsccPath <path to ISCC.exe>."
    }
}

$versionMatch = Select-String -Path $Entry -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
$sourceVersion = if ($versionMatch) { $versionMatch.Matches[0].Groups[1].Value } else { "0.0.0" }
if (-not $Version) {
    $Version = $sourceVersion
} elseif ($Version -ne $sourceVersion) {
    if ($privateBuild) { Fail "Private installer version '$Version' does not match APP_VERSION='$sourceVersion'." }
    Write-Warning "Build version '$Version' does not match APP_VERSION='$sourceVersion' in main.py."
    Write-Warning "The packaged app reports '$sourceVersion' from --version. Bump APP_VERSION in main.py to keep them in sync."
}

Write-Step "Building $AppName v$Version"
Write-Host "    repo   : $RepoRoot"
Write-Host "    python : $Python"

& $Python -c "import sys; print('    version:', sys.version.split()[0])"
if ($LASTEXITCODE -ne 0) { Fail "Cannot run '$Python'. Pass -Python <path-to-python.exe> or activate your venv." }

& $Python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail "PyInstaller is not installed for this Python.`n    $Python -m pip install -r requirements-dev.txt"
}

& $Python -c "import PyQt6, numpy, PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail "Runtime dependencies are incomplete.`n    $Python -m pip install -r requirements.txt"
}

# ------------------------------------------------------------------- build ---
# NOTE: PyInstaller 6 resolves *relative* --add-data / --icon paths against
# --specpath (_build/), not the current directory. Every path below is absolute;
# that is what previously broke the build with
#   ERROR: Unable to find '<repo>\_build\assets'.
$pyInstallerArgs = @(
    "-m", "PyInstaller"
    "--noconfirm"
    "--clean"
    "--onedir"
    "--windowed"
    "--noupx"
    "--name", $AppName
    "--icon", $IconPath
    "--paths", $RepoRoot
    "--distpath", $DistRoot
    "--workpath", $BuildDir
    "--specpath", $BuildDir
    "--exclude-module", "tkinter"
    "--exclude-module", "torch"
    "--exclude-module", "torchvision"
    "--exclude-module", "scipy"
    "--exclude-module", "matplotlib"
    "--exclude-module", "pandas"
    "--exclude-module", "cv2"
    "--exclude-module", "PyQt6.QtWebEngineCore"
    "--exclude-module", "PyQt6.QtWebEngineWidgets"
    "--exclude-module", "PyQt6.QtQml"
    "--exclude-module", "PyQt6.QtQuick"
    "--exclude-module", "PyQt6.Qt3DCore"
    "--exclude-module", "PyQt6.QtMultimedia"
    "--exclude-module", "PyQt6.QtDesigner"
    "--exclude-module", "PyQt6.QtTest"
)

foreach ($relative in $assets.Keys) {
    $destination = Split-Path -Parent "assets\$relative"
    $pyInstallerArgs += @("--add-data", "$($assets[$relative]);$destination")
}
Push-Location $RepoRoot
try {
    # PyInstaller replaces only the target app. Leave unrelated output alone.
    if (Test-Path -LiteralPath (Join-Path $AppOutDir "config")) {
        Fail "Found runtime settings in $AppOutDir. Move this portable copy before rebuilding."
    }
    New-Item -ItemType Directory -Force -Path $DistRoot, $BuildDir | Out-Null
    # Give Explorer and Task Manager the same name and version as the app.
    if ($sourceVersion -notmatch '^\d+\.\d+\.\d+$') { Fail "Invalid APP_VERSION: $sourceVersion" }
    $fileVersion = ($sourceVersion -replace '\.', ',') + ',0'
    $versionPath = Join-Path $BuildDir 'version_info.txt'
    $versionData = @"
VSVersionInfo(
    ffi=FixedFileInfo(filevers=($fileVersion), prodvers=($fileVersion),
        mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
    kids=[
        StringFileInfo([StringTable('080404b0', [
            StringStruct('FileDescription', '$AppName'),
            StringStruct('FileVersion', '$sourceVersion'),
            StringStruct('InternalName', '$AppName'),
            StringStruct('OriginalFilename', '$AppName.exe'),
            StringStruct('ProductName', '$AppName'),
            StringStruct('ProductVersion', '$sourceVersion')
        ])]),
        VarFileInfo([VarStruct('Translation', [2052, 1200])])
    ])
"@
    [IO.File]::WriteAllText($versionPath, $versionData, [Text.UTF8Encoding]::new($false))
    $pyInstallerArgs += @('--version-file', $versionPath)

    if ($privateBuild) {
        Write-Step "Compiling private 3D renderer"
        & (Join-Path $PSScriptRoot "build_surface.ps1")
        $renderer = Join-Path $BuildDir "GogaSurface.dll"
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $renderer -PathType Leaf) -or
            (Get-Item -LiteralPath $renderer).Length -eq 0) {
            Fail "Native renderer build failed: $renderer"
        }
        $pyInstallerArgs += @("--add-binary", "$renderer;.")
    }
    $pyInstallerArgs += $Entry
    & $Python @pyInstallerArgs
    if ($LASTEXITCODE -ne 0) { Fail "PyInstaller failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}

# ---------------------------------------------------------------- verify ---
Write-Step "Verifying bundle contents"

if (-not (Test-Path $ExePath)) { Fail "Expected executable not found: $ExePath" }

function Assert-BundleFile([string]$Pattern, [string]$Description) {
    $hit = Get-ChildItem -Path $AppOutDir -Recurse -Filter $Pattern -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $hit) { Fail "Bundle is incomplete: missing $Description ($Pattern)" }
    Write-Host "    ok  $($hit.FullName.Substring($AppOutDir.Length + 1))"
    return $hit.FullName
}

# Ensure MSVCP140.dll is also present at _internal\ root so clean Windows machines
# without Visual C++ Redistributable installed never prompt for missing runtime DLLs.
$internalDir = Join-Path $AppOutDir "_internal"
if ($privateBuild) {
    $resource = Join-Path $internalDir "GogaSurface.dll"
    if (-not (Test-Path -LiteralPath $resource -PathType Leaf) -or (Get-Item -LiteralPath $resource).Length -eq 0) {
        Fail "Private bundle is missing the renderer: $resource"
    }
    Write-Host "    ok  _internal\GogaSurface.dll"
}
$rootMsvcp = Join-Path $internalDir "MSVCP140.dll"
if (-not (Test-Path $rootMsvcp)) {
    $qtMsvcp = Get-ChildItem -Path $AppOutDir -Recurse -Filter "MSVCP140.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($qtMsvcp) {
        Copy-Item -LiteralPath $qtMsvcp.FullName -Destination $rootMsvcp -Force
        Write-Host "    copied MSVCP140.dll -> _internal\MSVCP140.dll"
    }
}

# Inno copies the entire runtime tree. Reject stale skins or extra artwork
# before compiling it, and verify every destination against the selected input.
$bundleAssets = Join-Path $internalDir "assets"
$packaged = @(Get-ChildItem -LiteralPath $bundleAssets -Recurse -Force -File)
if ($packaged.Count -ne $assets.Count) { Fail "Unexpected file count in $bundleAssets. Expected $($assets.Count)." }
foreach ($file in $packaged) {
    $relative = $file.FullName.Substring($bundleAssets.Length + 1)
    if (-not $assets.Contains($relative)) { Fail "Unexpected asset in bundle: $file" }
    $digest = (Get-FileHash -LiteralPath $file.FullName).Hash
    if ($digest -ne (Get-FileHash -LiteralPath $assets[$relative]).Hash) {
        Fail "Bundled asset differs from source: $relative"
    }
    if ($wardrobeBuild -and $file.Extension -eq ".webp") {
        $stock = if ($file.Name -in $nightFiles) { Join-Path $AssetsDir $file.Name } else { Join-Path $AssetsDir $relative }
        if ((Test-Path -LiteralPath $stock -PathType Leaf) -and $digest -eq (Get-FileHash -LiteralPath $stock).Hash) {
            Fail "Stock animation or poster in the private wardrobe: $relative"
        }
    }
}
Write-Host "    ok  $($assets.Count) assets verified across $($skinNames.Count) skins"
# Qt needs the Windows platform plugin or QApplication aborts immediately.
$null = Assert-BundleFile "qwindows.dll" "Qt platform plugin"
# PyQt6 / numpy link against the MSVC runtime.
$null = Assert-BundleFile "VCRUNTIME140.dll" "MSVC runtime"
$null = Assert-BundleFile "VCRUNTIME140_1.dll" "MSVC runtime (_1)"
$null = Assert-BundleFile "MSVCP140.dll" "MSVC C++ runtime"

$sizeMb = [math]::Round(((Get-ChildItem $AppOutDir -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "    bundle size: $sizeMb MB"

# ------------------------------------------------------------ smoke test ---
if (-not $SkipSmokeTest) {
    # Isolate from host Python/Qt env vars to simulate a clean Windows PC without Python installed
    $savedEnv = @{}
    foreach ($k in @("PYTHONPATH", "PYTHONHOME", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "GOGAPET_PRIVATE_SKIN", "GOGAPET_WARDROBE_DIR")) {
        $savedEnv[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
        [Environment]::SetEnvironmentVariable($k, $null, "Process")
    }
    try {
        Write-Step "Smoke-testing packaged exe (offline env check)"
        $check = Start-Process -FilePath $ExePath -ArgumentList "--check" -WindowStyle Hidden -PassThru -Wait
        if ($check.ExitCode -ne 0) {
            Fail "Packaged exe failed '--check' (exit $($check.ExitCode)). See $AppOutDir\env-check.txt"
        }
        $report = Join-Path $AppOutDir "env-check.txt"
        # 必须按 UTF-8 读：exe 由 Python 写出 UTF-8，PS 5.1 默认按 cp936 解码会变乱码。
        if (Test-Path $report) {
            Get-Content -LiteralPath $report -Encoding UTF8 | Where-Object { $_ -match '^\[' } | ForEach-Object { Write-Host "    $_" }
            Remove-Item -Force $report -ErrorAction SilentlyContinue
        }
        else {
            Write-Host "    (no env-check.txt written; run --check manually in a console)" -ForegroundColor Yellow
        }

        Write-Step "Smoke-testing packaged exe (window + skin decode)"
        $self = Start-Process -FilePath $ExePath -ArgumentList "--selftest" -WindowStyle Hidden -PassThru -Wait
        if ($self.ExitCode -ne 0) {
            Fail "Packaged exe failed '--selftest' (exit $($self.ExitCode))."
        }
        $selfReport = Join-Path $AppOutDir "self-test.txt"
        if (Test-Path $selfReport) {
            Get-Content -LiteralPath $selfReport -Encoding UTF8 | ForEach-Object { Write-Host "    $_" }
            Remove-Item -Force $selfReport -ErrorAction SilentlyContinue
        }
        # Only files produced by this test can be present in a fresh bundle.
        foreach ($folder in @("config", "logs")) {
            $testDir = Join-Path $AppOutDir $folder
            if (Test-Path -LiteralPath $testDir) {
                $resolved = (Resolve-Path -LiteralPath $testDir).Path
                if ($resolved -ne $testDir -or ((Get-Item -LiteralPath $testDir).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    Fail "Unexpected test output path: $testDir"
                }
                Remove-Item -LiteralPath $resolved -Recurse -Force
            }
        }
        Write-Host "    ok  window created and idle frames decoded"
    }
    finally {
        foreach ($k in $savedEnv.Keys) {
            [Environment]::SetEnvironmentVariable($k, $savedEnv[$k], "Process")
        }
    }
}
else {
    Write-Host "==> Skipping smoke test (-SkipSmokeTest)" -ForegroundColor Yellow
}

# ------------------------------------------------------------------- zip ---
if ($privateBuild) {
    Write-Step "Compiling local-only blossom installer"
    $installer = Join-Path $DistRoot "阿缘桌宠-安装包.exe"
    $isccArgs = @("/Q", "/DPrivateBuild=1", "/DMyAppVersion=$Version")
    if ($wardrobeBuild) { $isccArgs += "/DWardrobeBuild=1" }
    & $IsccPath @isccArgs (Join-Path $PSScriptRoot "installer.iss")
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $installer -PathType Leaf)) {
        Fail "Inno Setup did not produce a private installer (exit $LASTEXITCODE)."
    }
    $versionInfo = (Get-Item -LiteralPath $installer).VersionInfo
    if ($versionInfo.FileVersion.Trim() -ne $Version -or $versionInfo.ProductVersion.Trim() -ne $Version) {
        Fail "Installer file or product version does not match v$Version."
    }
    Write-Host "    $installer"
    Write-Host "    SHA256: $((Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash)"
}
elseif (-not $SkipZip) {
    Write-Step "Creating portable archive"
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    Compress-Archive -Path $AppOutDir -DestinationPath $ZipPath -CompressionLevel Optimal
    $zipMb = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
    Write-Host "    $ZipPath ($zipMb MB)"
}

Write-Host ""
Write-Host "==> Build completed successfully: $ExePath" -ForegroundColor Green
