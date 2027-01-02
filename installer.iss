; Perixis Windows Setup Installer (Inno Setup 6)
; Installs cleanly to %LOCALAPPDATA%\Programs\Perixis (no admin UAC required,
; so one-click in-app auto-updates always have write permission).

#ifndef MyAppVersion
  #define MyAppVersion "3.1.1"
#endif

[Setup]
AppId={{8D6B4A2E-1F3C-4B9E-9A7D-2C5E8F1A3B90}
AppName=Perixis
AppVersion={#MyAppVersion}
AppPublisher=Perixis Open Source
AppPublisherURL=https://github.com/ShaaRexx/Perixis
AppSupportURL=https://github.com/ShaaRexx/Perixis/issues
DefaultDirName={localappdata}\Programs\Perixis
DefaultGroupName=Perixis
AllowNoIcons=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Perixis-Setup
SetupIconFile=ui\assets\perixis.ico
UninstallDisplayIcon={app}\Perixis.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\Perixis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Perixis"; Filename: "{app}\Perixis.exe"
Name: "{group}\Perixis'i Kaldır"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Perixis"; Filename: "{app}\Perixis.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Perixis.exe"; Description: "{cm:LaunchProgram,Perixis}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Perixis.exe"; Flags: nowait; Check: WizardSilent and ShouldAutoLaunch

[Code]
function ShouldAutoLaunch: Boolean;
begin
  Result := ExpandConstant('{param:PERIXISUPDATE|0}') <> '1';
end;
