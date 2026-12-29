; Unsigned per-user preview installer. No research files or database are removed.
#ifndef AppVersion
  #error AppVersion required
#endif
[Setup]
AppId={{36C2942A-C9AF-4E0C-ABA6-DA9E996C1D31}
AppName=UBAAS
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\UBAAS
DefaultGroupName=UBAAS
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\UBAAS.exe
DisableProgramGroupPage=yes
[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\UBAAS"; Filename: "{app}\UBAAS.exe"
[Run]
Filename: "{app}\UBAAS.exe"; Description: "Open UBAAS"; Flags: nowait postinstall skipifsilent unchecked
