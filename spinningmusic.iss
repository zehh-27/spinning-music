#define MyAppName "Spinning Music"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "Spinning Music"
#define MyAppURL "https://spinningmusic.xo.je"
#define MyAppExeName "Spinning Music.exe"

[Setup]
AppId={{A82D71C4-9E31-4F62-B5C8-1D7A9032E641}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\Spinning Music
DefaultGroupName=Spinning Music
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=SpinningMusic-Setup-{#MyAppVersion}
SetupIconFile=logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\Spinning Music.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Spinning Music"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Spinning Music"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Spinning Music"; Flags: postinstall nowait skipifsilent

