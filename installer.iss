[Setup]
AppId=7KL.Audiobook.TTS.{#Compute}
AppName=7KL Audiobook TTS ({#Compute})
AppVersion=3.4.0
AppPublisher=7KL Audiobook TTS contributors
DefaultDirName={localappdata}\Programs\7KL-Audiobook-TTS-{#Compute}
DefaultGroupName=7KL Audiobook TTS ({#Compute})
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Dist}
OutputBaseFilename=7KL-Audiobook-TTS-{#Compute}-Setup
Compression=lzma2/fast
SolidCompression=yes
DiskSpanning=no
WizardStyle=modern
UninstallDisplayIcon={app}\7kl.ico
Uninstallable=yes
CreateUninstallRegKey=yes
UninstallDisplayName=7KL Audiobook TTS ({#Compute})
SetupIconFile={#Stage}\7kl.ico
LicenseFile={#Stage}\LICENSE
CloseApplications=yes
[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\7KL Audiobook TTS"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\7kl.ico"
Name: "{autodesktop}\7KL Audiobook TTS ({#Compute})"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\7kl.ico"; Tasks: desktopicon
Name: "{group}\Uninstall 7KL Audiobook TTS"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; Description: "Launch 7KL Audiobook TTS"; Flags: postinstall nowait skipifsilent
