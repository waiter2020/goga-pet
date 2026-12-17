#Requires -Version 5.1
<#
.SYNOPSIS
    Exercise the private Windows bundle without installing the release EXE.
.DESCRIPTION
    Build the bundle first. Tests run only inside a new, disposable directory.
    The isolated installer has a unique AppId and never creates shortcuts or
    registry entries. Never pass a live install path.
.PARAMETER PortableOnly
    Exercise a portable copy and skip Inno installation, upgrade and uninstall.
.PARAMETER RequireWardrobe
    Require all seven portrait skins and forbid shared night clips. Omit for
    automatic detection, including older blossom-only private builds.
.PARAMETER ResourcesOnly
    Check the file layout and installation rules without running any executables.
.EXAMPLE
    powershell -NoProfile -File tests\check_private_installer.ps1 -BundleDir .\dist-private\阿缘桌宠
#>
[CmdletBinding()]
param(
    [string]$BundleDir,
    [string]$IsccPath,
    [switch]$PortableOnly,
    [switch]$RequireWardrobe,
    [switch]$ResourcesOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$appName = '阿缘桌宠'
$exeName = "$appName.exe"
$appId = '{8C9B6E4A-2D3F-4E7B-9A1C-5F0D2E8B4A11}'
$mutexName = 'Global\VideoPet_SingleInstance_v1'
$installerScript = Join-Path $PSScriptRoot '..\packaging\installer.iss'
if (-not $BundleDir) { $BundleDir = Join-Path $PSScriptRoot "..\dist-private\$appName" }
$BundleDir = (Resolve-Path -LiteralPath $BundleDir).ProviderPath
$outfits = @('piggy','bear','christmas','christmas_sweater','suit','goga_king')
$skinIds = $outfits + 'blossom'
$nightFiles = @('offwork.webp','offwork_sleep.webp')
$wardrobeBuild = $RequireWardrobe -or (Test-Path -LiteralPath (Join-Path $BundleDir '_internal\assets\skins\piggy\surface.bin'))

function Assert-Condition([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

function Assert-PhysicalTree([string]$Path) {
    # Walk one level at a time. Never follow a junction during copy or cleanup.
    $item = Get-Item -LiteralPath $Path -Force
    Assert-Condition (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) "Link in test tree: $Path"
    if ($item.PSIsContainer) {
        foreach ($child in (Get-ChildItem -LiteralPath $Path -Force)) {
            if ($child.PSIsContainer -or ($child.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                Assert-PhysicalTree $child.FullName
            }
        }
    }
}

function Assert-TestAppIdle {
    # The scratch installer has its own AppId, no production mutex and no
    # shell integration. Only an instance running *inside* this test can
    # conflict with its files. Never stop a pet, including the test process.
    $programs = @($pet, (Join-Path $app 'GogaPet.exe'))
    foreach ($proc in (Get-Process -Name $appName,'GogaPet' -ErrorAction SilentlyContinue)) {
        if ($proc.Path -in $programs) {
            $script:canClean = $false
            throw "An instance is still using $app"
        }
    }
}

function Assert-Contents([string]$Path, [string[]]$Expected) {
    $items = @(Get-ChildItem -LiteralPath $Path -Force)
    $unexpected = @($items | Where-Object { $_.Name -cnotin $Expected })
    Assert-Condition ($items.Count -eq $Expected.Count -and $unexpected.Count -eq 0) "Unexpected or missing resources in $Path"
}

function Assert-Bundle([string]$Path) {
    $program = Get-Item -LiteralPath (Join-Path $Path $exeName)
    Assert-Condition (-not $program.PSIsContainer -and $program.Length -gt 0) "Missing or empty $exeName"
    Assert-Condition (-not (Test-Path -LiteralPath (Join-Path $Path 'GogaPet.exe'))) 'Found obsolete GogaPet.exe'
    $renderer = Get-Item -LiteralPath (Join-Path $Path '_internal\GogaSurface.dll')
    Assert-Condition (-not $renderer.PSIsContainer -and $renderer.Length -gt 0) 'Missing or empty 3D renderer'
    $assets = Join-Path $Path '_internal\assets'
    $skins = Join-Path $assets 'skins'
    $rootFiles = @('app_icon.ico','skins')
    if (-not $wardrobeBuild) { $rootFiles += $nightFiles }
    Assert-Contents $assets $rootFiles
    Assert-Contents $skins $skinIds
    foreach ($id in $skinIds) {
        $skin = Join-Path $skins $id
        $files = @('meta.json','poster.webp','idle.webp','typing.webp','mouse.webp','slam.webp')
        if ($wardrobeBuild -or $id -eq 'blossom') { $files += $nightFiles + 'surface.bin' }
        Assert-Contents $skin $files
        foreach ($name in $files) {
            $file = Get-Item -LiteralPath (Join-Path $skin $name)
            Assert-Condition (-not $file.PSIsContainer -and $file.Length -gt 0) "Invalid skin resource: $file"
        }
        $meta = Get-Content -LiteralPath (Join-Path $skin 'meta.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        Assert-Condition ($meta.id -ceq $id) "Incorrect skin ID in $skin"
        if ($wardrobeBuild -and $id -ne 'blossom') {
            Assert-Condition ($meta.portrait_rig -ceq 'blossom-v6') "Incorrect portrait rig in $skin"
        }
    }
    # The references are JPEGs. Check the signature too, even for renamed files.
    foreach ($file in (Get-ChildItem -LiteralPath $Path -Recurse -Force -File)) {
        if ($file.Name -match '(?i)^codex-clipboard-|[.](jpe?g|jpe|heic|heif|avif|dng|tiff?|cr[23]|arw|nef|raw)$') {
            throw "Possible original photograph: $file"
        }
        $stream = $file.OpenRead()
        try {
            if ($stream.ReadByte() -eq 255 -and $stream.ReadByte() -eq 216 -and $stream.ReadByte() -eq 255) {
                throw "JPEG file in bundle: $file"
            }
        } finally { $stream.Dispose() }
    }
}

function Invoke-TestProcess([string]$Exe, [string[]]$Arguments) {
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $Exe
    $start.WorkingDirectory = $scratch
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $start.Arguments = ($Arguments | ForEach-Object {
        if ($_ -match '["\r\n]') { throw 'Unsafe argument' }
        '"' + $_ + '"'
    }) -join ' '
    foreach ($key in 'LOCALAPPDATA','APPDATA','TEMP','TMP') { $start.EnvironmentVariables[$key] = $scratch }
    foreach ($key in 'PYTHONHOME','PYTHONPATH','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','GOGAPET_PRIVATE_SKIN','GOGAPET_WARDROBE_DIR') {
        $start.EnvironmentVariables.Remove($key)
    }
    $start.EnvironmentVariables['QT_QPA_PLATFORM'] = 'offscreen'
    $start.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $start.EnvironmentVariables['PYTHONUTF8'] = '1'
    $process = [Diagnostics.Process]::Start($start)
    try {
        if (-not $process.WaitForExit(180000)) {
            $script:canClean = $false
            throw "Timed out waiting for $Exe. Check the test process before removing $scratch."
        }
        Assert-Condition ($process.ExitCode -eq 0) "$Exe exited with code $($process.ExitCode)"
    } finally { $process.Dispose() }
}

function Write-TestJson([string]$Path, $Value) {
    [IO.File]::WriteAllText($Path, (ConvertTo-Json -InputObject $Value -Depth 8), [Text.UTF8Encoding]::new($false))
}

function Invoke-PetCheck([string]$ExpectedSkin) {
    $report = Join-Path $app 'self-test.txt'
    if (Test-Path -LiteralPath $report) { Remove-Item -LiteralPath $report }
    Invoke-TestProcess $pet @('--selftest')
    $result = Get-Content -LiteralPath $report -Raw -Encoding UTF8
    Assert-Condition ($result.StartsWith("$appName self-test:") -and $result -match 'PASS' -and
        $result -match 'blossom') "Failed self-test: $result"
    Assert-Condition ($result -match "active=$ExpectedSkin\s") "Unexpected active skin: $result"
    if ($wardrobeBuild -or $ExpectedSkin -eq 'blossom') {
        Assert-Condition ($result -match 'surface=True') "Native renderer did not draw the pet: $result"
    }
    $saved = Get-Content -LiteralPath $settings -Raw -Encoding UTF8 | ConvertFrom-Json
    Assert-Condition ($saved.skin -eq $ExpectedSkin) "Expected $ExpectedSkin, got $($saved.skin)"
    Assert-Condition ($saved.blossom_applied -eq $true) 'Missing one-time migration marker'
    return $saved
}

function Get-CheckedSection([string]$Name, [string[]]$Expected) {
    # Never include arbitrary code from the production installer. Fail closed
    # if copying files or removing logs would escape the temporary app folder.
    $section = [regex]::Matches($source, "(?ims)^\[$Name\][^\S\r\n]*\r?\n(.*?)(?=^\[|\z)")
    Assert-Condition ($section.Count -eq 1) "Expected a single [$Name] section"
    $body = @($section[0].Groups[1].Value -split '\r?\n' | ForEach-Object { $_.Trim() } |
        Where-Object { $_ -and -not $_.StartsWith(';') })
    $newline = [Environment]::NewLine
    Assert-Condition (($body -join $newline) -ceq ($Expected -join $newline)) "Review changed [$Name] rules before testing"
    return ($Expected -join $newline)
}

function New-TestInstaller {
    # Use one random AppId per test for both install and upgrade. Never share
    # the real uninstall history, registry, shell, startup or run entries.
    $scriptPath = Join-Path $scratch 'test.iss'
    $wardrobeDefine = if ($wardrobeBuild) { '#define WardrobeBuild 1' } else { '' }
    $iss = @"
#define BundleDir "$BundleDir"
#define MyAppExeName "$exeName"
$wardrobeDefine
[Setup]
AppId=isolated-check-$token
AppName=$appName isolated check
AppVersion=$expectedVersion
DefaultDirName=$app
UsePreviousAppDir=no
UsePreviousTasks=no
UsePreviousGroup=no
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
CloseApplications=no
RestartApplications=no
CreateUninstallRegKey=no
Uninstallable=yes
OutputDir=$scratch
OutputBaseFilename=setup-test
Compression=none
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
[InstallDelete]
$installDeleteRules
[Files]
$fileRules
[UninstallDelete]
$deleteRules
"@
    [IO.File]::WriteAllText($scriptPath, $iss, [Text.UTF8Encoding]::new($true))
    Invoke-TestProcess $IsccPath @('/Q', $scriptPath)
    Assert-Condition (Test-Path -LiteralPath $setup -PathType Leaf) 'ISCC did not produce the isolated installer'
}

function Invoke-Overlay {
    if ($skipReason) {
        if (-not (Test-Path -LiteralPath $app)) { $null = New-Item -Path $app -ItemType Directory }
        foreach ($entry in $exeName,'_internal') {
            Copy-Item -LiteralPath (Join-Path $BundleDir $entry) -Destination $app -Recurse -Force
        }
    } else {
        Assert-TestAppIdle
        Invoke-TestProcess $setup @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOICONS',"/DIR=$app")
    }
    Assert-PhysicalTree $app
    Assert-Bundle $app
}

function Get-Digest([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

Assert-Condition ($env:OS -eq 'Windows_NT') 'Windows is required'
$versionMatch = Select-String -LiteralPath (Join-Path $PSScriptRoot '..\main.py') -Encoding UTF8 -Pattern '^APP_VERSION\s*=\s*"(\d+\.\d+\.\d+)"'
Assert-Condition ($null -ne $versionMatch) 'Missing APP_VERSION in main.py'
$expectedVersion = $versionMatch.Matches[0].Groups[1].Value
$source = Get-Content -LiteralPath $installerScript -Raw -Encoding UTF8
$lines = $source -split '\r?\n' | ForEach-Object { $_.Trim() }
Assert-Condition ($lines -ccontains "AppId={$appId") 'The production AppId changed'
Assert-Condition ($lines -ccontains "AppMutex=$mutexName") 'The production mutex changed'
Assert-Condition ($lines -ccontains 'UsePreviousAppDir=yes') 'Upgrades must reuse the previous application directory'
Assert-Condition ($lines -ccontains ('#define MyAppName "{0}"' -f $appName)) 'Unexpected product name'
Assert-Condition ($lines -ccontains ('#define MyAppExeName "{0}"' -f $exeName)) 'Unexpected executable name'
Assert-Condition ($lines -ccontains ('#define BundleDir "..\dist-private\{0}"' -f $appName)) 'Unexpected private build path'
Assert-Condition ($lines -ccontains ('#define MyAppVersion "{0}"' -f $expectedVersion)) 'Installer version differs from main.py'

# Validate the whole production section. Only local {app} rules are allowed
# into test.iss, even when Inno resolves shell folders outside the sandbox.
$legacyExeRule = 'Type: files; Name: "{app}\GogaPet.exe"'
$shortcutRules = @(
    'Type: files; Name: "{autodesktop}\咕咕嘎嘎视频桌宠.lnk"'
    'Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\咕咕嘎嘎视频桌宠.lnk"'
    'Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\咕咕嘎嘎视频桌宠 环境自检.lnk"'
    'Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\{cm:UninstallProgram,咕咕嘎嘎视频桌宠}.lnk"'
    'Type: dirifempty; Name: "{autoprograms}\咕咕嘎嘎视频桌宠"'
)
$wardrobeRules = @(
    '#ifdef WardrobeBuild'
    'Type: files; Name: "{app}\_internal\assets\offwork.webp"'
    'Type: files; Name: "{app}\_internal\assets\offwork_sleep.webp"'
    '#endif'
)
$null = Get-CheckedSection 'InstallDelete' (@($legacyExeRule) + $shortcutRules + $wardrobeRules)
$installDeleteRules = (@($legacyExeRule) + $wardrobeRules) -join [Environment]::NewLine
$fileRules = Get-CheckedSection 'Files' @(
    'Source: "{#BundleDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion'
    'Source: "{#BundleDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs'
)
$deleteRules = Get-CheckedSection 'UninstallDelete' @('Type: filesandordirs; Name: "{app}\logs"')
Assert-Condition (-not (Test-Path -LiteralPath (Join-Path $BundleDir 'config'))) 'Use the clean build output, not a live copy'
Assert-PhysicalTree $BundleDir
Assert-Bundle $BundleDir
if ($ResourcesOnly) {
    Write-Host "PASS private bundle resources and installer rules (wardrobe=$wardrobeBuild)"
    return
}

$skipReason = if ($PortableOnly) { 'portable-only mode requested' } else { $null }
if (-not $skipReason) {
    if (-not $IsccPath) {
        $compiler = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($compiler) { $IsccPath = $compiler.Source }
        elseif (Test-Path -LiteralPath "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") {
            $IsccPath = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        }
        else { $IsccPath = [Environment]::ExpandEnvironmentVariables('%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe') }
    }
    if (-not (Test-Path -LiteralPath $IsccPath -PathType Leaf)) { $skipReason = 'ISCC.exe was not found' }
    else { $IsccPath = (Resolve-Path -LiteralPath $IsccPath).ProviderPath }
}
if ($skipReason) { Write-Warning "SKIP Inno install/upgrade/uninstall: $skipReason. Testing a portable copy." }

$temp = Get-Item -LiteralPath ([IO.Path]::GetTempPath()) -Force
foreach ($path in $temp.FullName, $BundleDir) {
    Assert-Condition ($path -match '^[A-Za-z]:\\' -and $path -notmatch '[{}"\r\n\[\]]') "Unsafe test path: $path"
}
for ($dir = $temp; $null -ne $dir; $dir = $dir.Parent) {
    Assert-Condition (-not ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Refusing a redirected temporary directory'
}
$token = [guid]::NewGuid().ToString('N')
$leaf = "goga-test-$token"
$scratch = Join-Path $temp.FullName $leaf
$app = Join-Path $scratch $appName
$setup = Join-Path $scratch 'setup-test.exe'
$pet = Join-Path $app $exeName
$settings = Join-Path $app 'config\settings.json'
$todos = Join-Path $app 'config\todos.json'
$canClean = $true
$null = New-Item -Path $scratch -ItemType Directory -ErrorAction Stop
try {
    if (-not $skipReason) { New-TestInstaller }
    Invoke-Overlay
    Assert-Condition (-not (Test-Path -LiteralPath $settings)) 'Fresh installation contains settings'
    Assert-Condition (-not (Test-Path -LiteralPath $todos)) 'Fresh installation contains todos'
    Invoke-TestProcess $pet @('--version')
    $version = Get-Content -LiteralPath (Join-Path $app 'env-check.txt') -Raw -Encoding UTF8
    Assert-Condition ($version.StartsWith("$appName $expectedVersion ")) "Expected $appName $expectedVersion, got $version"
    Invoke-TestProcess $pet @('--check')
    $null = Invoke-PetCheck 'blossom'
    Write-Host 'PASS fresh startup, resource checks, default skin and self-test'

    # Replay the files an older version would leave in a writable installation.
    Write-TestJson $settings ([ordered]@{
        skin = 'suit'; pos = @(48,64); size = 252; always_on_top = $false
        show_key_popups = $false; timer_mode = 'elapsed'; off_work_time = '17:23'; sentinel = $token
    })
    Write-TestJson $todos @(@{ id = $token; text = '保留这条待办'; done = $false; created_at = '2025-01-01 10:00' })
    $oldHash = Get-Digest $settings
    $todosHash = Get-Digest $todos
    $poster = Join-Path $app '_internal\assets\skins\blossom\poster.webp'
    # All existing skin files must be replaced, including the six stock IDs.
    $resources = @{}
    $assets = Join-Path $app '_internal\assets'
    $renderer = Get-Item -LiteralPath (Join-Path $app '_internal\GogaSurface.dll')
    foreach ($file in (Get-ChildItem -LiteralPath $assets -File -Recurse) + $renderer) {
        $resources[$file.FullName] = Get-Digest $file.FullName
        [IO.File]::WriteAllText($file.FullName, 'stale file in test installation')
    }
    if (-not $skipReason) {
        # Only the Inno overlay executes [InstallDelete]. Assert-Bundle checks
        # that the obsolete executable and shared night clips disappear.
        Rename-Item -LiteralPath $pet -NewName 'GogaPet.exe'
        if ($wardrobeBuild) {
            foreach ($name in $nightFiles) { [IO.File]::WriteAllText((Join-Path $assets $name), 'legacy night clip') }
        }
    }
    Invoke-Overlay
    foreach ($path in $resources.Keys) {
        Assert-Condition ((Get-Digest $path) -eq $resources[$path]) "Overlay did not replace stale resource $path"
    }
    Assert-Condition ((Get-Digest $settings) -eq $oldHash) 'Overlay changed existing settings'
    Assert-Condition ((Get-Digest $todos) -eq $todosHash) 'Overlay changed existing todos'
    $saved = Invoke-PetCheck 'blossom'
    Assert-Condition ($saved.sentinel -eq $token -and $saved.size -eq 252 -and -not $saved.always_on_top -and
        -not $saved.show_key_popups -and $saved.off_work_time -eq '17:23' -and ($saved.pos -join ',') -eq '48,64') 'Lost old preferences'
    # Simulate the persisted choice from the skin menu, not a UI click.
    $selections = if ($wardrobeBuild) { $outfits } else { 'bear' }
    foreach ($id in $selections) {
        $saved.skin = $id
        Write-TestJson $settings $saved
        $saved = Invoke-PetCheck $id
        Write-Host "PASS persisted skin and self-test: $id"
    }
    Assert-Condition ((Get-Digest $todos) -eq $todosHash) 'Startup changed todos'
    Write-Host 'PASS overlay, settings and todos, one-time migration, subsequent user selection'

    if (-not $skipReason) {
        Assert-TestAppIdle
        $uninstall = Join-Path $app 'unins000.exe'
        $settingsHash = Get-Digest $settings
        Invoke-TestProcess $uninstall @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
        Assert-Condition (-not (Test-Path -LiteralPath $pet) -and -not (Test-Path -LiteralPath $poster)) 'Uninstall left application files'
        Assert-Condition ((Get-Digest $settings) -eq $settingsHash -and (Get-Digest $todos) -eq $todosHash) 'Uninstall changed user data'
        Write-Host 'PASS isolated Inno install, upgrade and uninstall'
    }
} finally {
    if ($canClean) {
        $root = Get-Item -LiteralPath $scratch -Force
        Assert-Condition ($root.FullName -eq $scratch -and $root.Name -ceq "goga-test-$token" -and
            $root.Parent.FullName.TrimEnd('\') -eq $temp.FullName.TrimEnd('\')) "Unsafe cleanup path: $scratch"
        # The uninstaller's helper releases its temporary executable a little
        # after the parent has exited. Retry only inside this verified run.
        for ($attempt = 0; $attempt -lt 40; $attempt++) {
            if (-not (Test-Path -LiteralPath $root.FullName)) { break }
            try {
                Assert-PhysicalTree $root.FullName
                Remove-Item -LiteralPath $root.FullName -Recurse -Force -ErrorAction Stop
                break
            } catch {
                if ($attempt -eq 39 -or $_.Exception.Message -like 'Link in test tree:*') { throw }
                Start-Sleep -Milliseconds 250
            }
        }
    }
}
