#ifndef MyAppVersion
  #define MyAppVersion "1.9.1"
#endif

#define MyAppName "阿缘桌宠"
#define MyAppPublisher "waiter2020"
#define MyAppURL "https://github.com/waiter2020/goga-pet"
#define MyAppExeName "阿缘桌宠.exe"

#ifdef PrivateBuild
  #define BundleDir "..\dist-private\阿缘桌宠"
#else
  #define BundleDir "..\dist\阿缘桌宠"
#endif

[Setup]
AppId={{8C9B6E4A-2D3F-4E7B-9A1C-5F0D2E8B4A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
UsePreviousAppDir=yes
DefaultGroupName={#MyAppName}
UsePreviousGroup=no
AllowNoIcons=yes
LicenseFile=..\LICENSE
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoVersion={#MyAppVersion}
VersionInfoTextVersion={#MyAppVersion}
#ifdef PrivateBuild
OutputDir=..\dist-private
OutputBaseFilename=阿缘桌宠-安装包
#else
OutputDir=..\dist
OutputBaseFilename=AyuanPet-Windows-Setup
#endif
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; 只支持 Windows 10/11 64 位：运行包内含 python3xx.dll + PyQt6 x64
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 默认「仅为我安装」，装到 %LOCALAPPDATA%\Programs，不需要管理员权限
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; 桌宠正在运行时提示先退出，避免覆盖正在使用的 dll
AppMutex=Global\VideoPet_SingleInstance_v1
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:AutoStartProgram,{#MyAppName}}"; GroupDescription: "{cm:AutoStartProgramGroupDescription}"; Flags: unchecked

[InstallDelete]
; 仅清理旧版主程序及其默认快捷方式，保留安装目录和用户配置。
Type: files; Name: "{app}\GogaPet.exe"
Type: files; Name: "{autodesktop}\咕咕嘎嘎视频桌宠.lnk"
Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\咕咕嘎嘎视频桌宠.lnk"
Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\咕咕嘎嘎视频桌宠 环境自检.lnk"
Type: files; Name: "{autoprograms}\咕咕嘎嘎视频桌宠\{cm:UninstallProgram,咕咕嘎嘎视频桌宠}.lnk"
Type: dirifempty; Name: "{autoprograms}\咕咕嘎嘎视频桌宠"
#ifdef WardrobeBuild
; 从旧版升级时只清理旧版共享夜间动画。新版每套服装均自带夜间动画。
Type: files; Name: "{app}\_internal\assets\offwork.webp"
Type: files; Name: "{app}\_internal\assets\offwork_sleep.webp"
#endif

[Files]
; 仅复制程序和运行资源，防止自测或本地运行生成的 config、logs 覆盖用户数据。
Source: "{#BundleDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} 环境自检"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--check"; Flags: runminimized
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; 沿用原有启动项的内部键名，以便覆盖升级时更新路径。
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "GogaPet"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清理运行日志；config\ 里的用户设置保留，便于重装后继续使用
Type: filesandordirs; Name: "{app}\logs"
