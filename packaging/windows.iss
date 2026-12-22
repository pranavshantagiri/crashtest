#define Version GetEnv("CRASHTEST_VERSION")
[Setup]
AppId={{6F0B8B55-7E0C-4B3E-9C55-3A0F6E2D9C11}
AppName=CrashTest
AppVersion={#Version}
AppPublisherURL=https://github.com/pranavshantagiri/crashtest
DefaultDirName={autopf}\CrashTest
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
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
Name: "{autodesktop}\CrashTest"; Filename: "{app}\CrashTest.exe"
[Run]
Filename: "{app}\CrashTest.exe"; Flags: nowait skipifsilent
[Code]
// With every page switched off, Inno Setup still stops at "Ready to install". Opening the installer was the decision, so go on.
var Timer: LongWord;
function SetTimer(Wnd, Id, Ms, Callback: LongWord): LongWord; external 'SetTimer@user32.dll stdcall';
function KillTimer(Wnd, Id: LongWord): LongWord; external 'KillTimer@user32.dll stdcall';

procedure GoOn(Wnd, Msg, Id, Time: LongWord);
begin
  if not WizardForm.Visible then Exit;
  KillTimer(0, Timer);
  if WizardForm.CurPageID = wpReady then WizardForm.NextButton.OnClick(WizardForm.NextButton);
end;

procedure InitializeWizard;
begin
  if not WizardSilent then Timer := SetTimer(0, 0, 100, CreateCallback(@GoOn));
end;
