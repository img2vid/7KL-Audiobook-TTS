#define AppName "7KL Audiobook TTS"
[Setup]
AppId=7KL.Audiobook.TTS.Piper
AppName={#AppName} (CPU)
AppVersion=4.3.1
AppPublisher=7KL Audiobook TTS contributors
DefaultDirName={localappdata}\Programs\7KL-Audiobook-TTS-Piper
DefaultGroupName=7KL Audiobook TTS (Piper CPU)
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Dist}
OutputBaseFilename=7KL-Audiobook-TTS-Piper-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#SourceRoot}\7kl.ico
LicenseFile={#SourceRoot}\LICENSE
UninstallDisplayIcon={app}\7kl.ico
Uninstallable=yes
CreateUninstallRegKey=yes
UninstallDisplayName=7KL Audiobook TTS (CPU)
CloseApplications=yes
[Files]
Source: "{#SourceRoot}\*"; DestDir: "{app}\bootstrap"; Flags: ignoreversion recursesubdirs createallsubdirs
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\7KL Audiobook TTS"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\7kl.ico"
Name: "{autodesktop}\7KL Audiobook TTS (CPU)"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\7kl.ico"; Tasks: desktopicon
Name: "{group}\Uninstall 7KL Audiobook TTS"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; Description: "Launch 7KL Audiobook TTS"; Flags: postinstall nowait skipifsilent
[UninstallDelete]
Type: filesandordirs; Name: "{app}\bootstrap"
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\upstream"
Type: filesandordirs; Name: "{app}\espeak"
Type: filesandordirs; Name: "{app}\ModelPack"
Type: files; Name: "{app}\desktop.py"
Type: files; Name: "{app}\worker.py"
Type: files; Name: "{app}\audiobook.py"
Type: files; Name: "{app}\test_audiobook.py"
Type: files; Name: "{app}\test_worker.py"
Type: files; Name: "{app}\test_desktop.py"
Type: files; Name: "{app}\README.md"
Type: files; Name: "{app}\production.py"
Type: files; Name: "{app}\studio.py"
Type: files; Name: "{app}\test_production.py"
Type: files; Name: "{app}\LICENSE"
Type: files; Name: "{app}\NOTICE.md"
Type: files; Name: "{app}\THIRD_PARTY.md"
Type: files; Name: "{app}\UPSTREAM-LICENSE.txt"
Type: files; Name: "{app}\requirements-windows.txt"
Type: files; Name: "{app}\dependencies.json"
Type: files; Name: "{app}\7kl.ico"
Type: files; Name: "{app}\7kl.svg"
Type: files; Name: "{app}\compute.txt"
Type: filesandordirs; Name: "{app}\ThirdPartyLicenses"
Type: files; Name: "{app}\manifest.json"
Type: files; Name: "{app}\not-bundled.json"
Type: filesandordirs; Name: "{app}\voices"
Type: files; Name: "{app}\requirements-cpu.txt"
Type: files; Name: "{app}\wide_languages.py"
Type: files; Name: "{app}\language_catalog_data.py"
Type: files; Name: "{app}\test_wide_languages.py"
Type: files; Name: "{app}\language_regions.py"
Type: files; Name: "{app}\narration_quality.py"
Type: files; Name: "{app}\test_narration_quality.py"
Type: files; Name: "{app}\espeak_enhance.py"
[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Params: String;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := 'Installing bundled Piper and remaining CPU dependencies. See the PowerShell window.';
    Params := '-NoLogo -NoProfile -ExecutionPolicy Bypass -File "' +
      ExpandConstant('{app}\bootstrap\build.ps1') + '" -Compute CPU -InstallTo "' +
      ExpandConstant('{app}') + '"';
    if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params,
      ExpandConstant('{app}\bootstrap'), SW_SHOW, ewWaitUntilTerminated, ResultCode) then
      RaiseException('Could not launch dependency installation.');
    if ResultCode <> 0 then
      RaiseException('Dependency installation failed. See bootstrap\build.log in the installation folder.');
  end;
end;
