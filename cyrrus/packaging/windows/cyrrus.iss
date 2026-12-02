; Inno Setup script for Cyrrus Windows desktop app
; Build with:
;   iscc /DAppVersion=0.3.0 /DSourceDir=dist-app\Cyrrus /DOutputDir=release-assets cyrrus\packaging\windows\cyrrus.iss

#ifndef AppVersion
  #define AppVersion "0.3.0"
#endif

#ifndef SourceDir
  #define SourceDir "..\..\dist-app\Cyrrus"
#endif

#ifndef OutputDir
  #define OutputDir "..\..\release-assets"
#endif

[Setup]
AppId={{7B6F1B8A-8D2F-4F9D-9E6A-3C4A5F1D9B2E}
AppName=Cyrrus
AppVersion={#AppVersion}
AppVerName=Cyrrus {#AppVersion}
AppPublisher=Cyrrus
DefaultDirName={localappdata}\Programs\Cyrrus
DefaultGroupName=Cyrrus
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Cyrrus-Setup-{#AppVersion}-x64
SetupIconFile=cyrrus.ico
UninstallDisplayIcon={app}\Cyrrus.exe
UninstallDisplayName=Cyrrus
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Start Cyrrus automatically when you sign in to Windows"; GroupDescription: "Startup:" ; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Cyrrus"; Filename: "{app}\Cyrrus.exe"
Name: "{group}\Uninstall Cyrrus"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Cyrrus"; Filename: "{app}\Cyrrus.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Cyrrus"; ValueData: """{app}\Cyrrus.exe"""; Flags: uninsdeletevalue; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Cyrrus"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Cyrrus.exe"; Description: "{cm:LaunchProgram,Cyrrus}"; Flags: nowait postinstall skipifsilent
