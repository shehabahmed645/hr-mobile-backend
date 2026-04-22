; HR System Setup (Inno Setup) - Final
#define MyAppName "HR System Pro"
#define MyAppExeName "HR System Pro.exe"
#define MyAppVersion "1.0"

[Setup]
AppId={{8F3B7A2E-7F33-4C0D-9D24-0B7B6A1B4E21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Shehab Ahmed
AppPublisherURL=
AppSupportURL=
AppUpdatesURL=
DefaultDirName={pf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=output
OutputBaseFilename=HR_System_Pro_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
WizardImageFile=installer_assets\wizard_left.bmp
WizardSmallImageFile=installer_assets\wizard_small.bmp

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات:"; Flags: checkedonce

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs
Source: "tools\backup_hr_db.bat"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "tools\install_backup_task.ps1"; DestDir: "{app}\tools"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{group}\نسخ احتياطي للبيانات"; Filename: "{app}\tools\backup_hr_db.bat"

[Run]
Filename: "{app}\tools\install_backup_task.ps1"; Parameters: "-Install"; Flags: postinstall shellexec runascurrentuser skipifsilent
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل HR System"; Flags: nowait postinstall skipifsilent
