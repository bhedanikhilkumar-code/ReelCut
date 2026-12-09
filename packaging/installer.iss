; Inno Setup script for ReelCut. Build after PyInstaller:
;   ISCC /DAppVersion=0.2.0 packaging\installer.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8B7E3C41-5D2A-4F6B-9C1E-REELCUT00001}
AppName=ReelCut
AppVersion={#AppVersion}
AppPublisher=bhedanikhilkumar-code
AppPublisherURL=https://github.com/bhedanikhilkumar-code/ReelCut
DefaultDirName={autopf}\ReelCut
DefaultGroupName=ReelCut
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=ReelCut-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=ReelCut

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\ReelCut\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ReelCut"; Filename: "{app}\ReelCut.exe"
Name: "{group}\Uninstall ReelCut"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ReelCut"; Filename: "{app}\ReelCut.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ReelCut.exe"; Description: "Start ReelCut now"; Flags: nowait postinstall skipifsilent
