; SPDX-License-Identifier: GPL-3.0-or-later
; Instalador de JUMP-CYBERSUTRO para Windows 10/11 (Inno Setup 6).
; Se compila en GitHub Actions: iscc /DAppVersion=X.Y.Z packaging\windows\installer.iss
; Instala solo para el usuario actual (sin permisos de administrador). Los datos de los atletas
; viven aparte, en %LOCALAPPDATA%\JUMP-CYBERSUTRO, y no se borran al desinstalar.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8E3C5B51-6A0F-4C7E-9D1B-2F4A7C9E0B13}
AppName=JUMP-CYBERSUTRO
AppVersion={#AppVersion}
AppVerName=JUMP-CYBERSUTRO {#AppVersion}
AppPublisher=Luis Salinas
AppPublisherURL=https://github.com/CyberSutro/jump-cybersutro
AppSupportURL=https://github.com/CyberSutro/jump-cybersutro/issues
DefaultDirName={localappdata}\Programs\JUMP-CYBERSUTRO
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=JUMP-CYBERSUTRO-Setup
SetupIconFile=jump-cybersutro.ico
UninstallDisplayIcon={app}\JUMP-CYBERSUTRO.exe
UninstallDisplayName=JUMP-CYBERSUTRO
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\JUMP-CYBERSUTRO\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENCIA.txt"; Flags: ignoreversion
Source: "..\..\DEDICATORIA.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\JUMP-CYBERSUTRO"; Filename: "{app}\JUMP-CYBERSUTRO.exe"
Name: "{autoprograms}\JUMP-CYBERSUTRO (demostración)"; Filename: "{app}\JUMP-CYBERSUTRO.exe"; Parameters: "--demo"; Comment: "Prueba la app sin alfombra (saltos simulados)"
Name: "{autodesktop}\JUMP-CYBERSUTRO"; Filename: "{app}\JUMP-CYBERSUTRO.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JUMP-CYBERSUTRO.exe"; Description: "{cm:LaunchProgram,JUMP-CYBERSUTRO}"; Flags: nowait postinstall skipifsilent
