#define Version GetEnv("CRASHTEST_VERSION")
[Setup]
AppId={{6F0B8B55-7E0C-4B3E-9C55-3A0F6E2D9C11}
AppName=CrashTest
AppVersion={#Version}
AppPublisherURL=https://github.com/pranavshantagiri/crashtest
DefaultDirName={autopf}\CrashTest
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=CrashTest-Windows-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\CrashTest.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "..\dist\CrashTest\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
[Icons]
Name: "{autoprograms}\CrashTest"; Filename: "{app}\CrashTest.exe"
Name: "{autodesktop}\CrashTest"; Filename: "{app}\CrashTest.exe"; Tasks: desktop
[Tasks]
Name: desktop; Description: "Put CrashTest on the desktop"
[Run]
Filename: "{app}\CrashTest.exe"; Description: "Open CrashTest"; Flags: nowait postinstall skipifsilent
