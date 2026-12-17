; SPDX-License-Identifier: GPL-3.0-or-later
; Instalador de CYBER-JUMP para Windows 10/11 (Inno Setup 6).
; Se compila en GitHub Actions: iscc /DAppVersion=X.Y.Z packaging\windows\installer.iss
; Instala solo para el usuario actual (sin permisos de administrador). Los datos de los atletas
; viven aparte, en %LOCALAPPDATA%\CYBER-JUMP, y no se borran al desinstalar.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8E3C5B51-6A0F-4C7E-9D1B-2F4A7C9E0B13}
AppName=CYBER-JUMP
AppVersion={#AppVersion}
AppVerName=CYBER-JUMP {#AppVersion}
AppPublisher=Luis Salinas
AppPublisherURL=https://github.com/CyberSutro/jump-cybersutro
AppSupportURL=https://github.com/CyberSutro/jump-cybersutro/issues
DefaultDirName={localappdata}\Programs\CYBER-JUMP
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=CYBER-JUMP-Setup
SetupIconFile=cyber-jump.ico
UninstallDisplayIcon={app}\CYBER-JUMP.exe
UninstallDisplayName=CYBER-JUMP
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
Source: "..\..\dist\CYBER-JUMP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENCIA.txt"; Flags: ignoreversion
Source: "..\..\DEDICATORIA.md"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Versiones anteriores se llamaban JUMP-CYBERSUTRO: se quitan su programa y sus accesos directos.
; Sus datos los traslada la app sola a %LOCALAPPDATA%\CYBER-JUMP al abrirse.
Type: files; Name: "{app}\JUMP-CYBERSUTRO.exe"
Type: files; Name: "{autoprograms}\JUMP-CYBERSUTRO.lnk"
Type: files; Name: "{autoprograms}\JUMP-CYBERSUTRO (demostración).lnk"
Type: files; Name: "{autodesktop}\JUMP-CYBERSUTRO.lnk"

[Icons]
Name: "{autoprograms}\CYBER-JUMP"; Filename: "{app}\CYBER-JUMP.exe"
Name: "{autoprograms}\CYBER-JUMP (demostración)"; Filename: "{app}\CYBER-JUMP.exe"; Parameters: "--demo"; Comment: "Prueba la app sin alfombra (saltos simulados)"
Name: "{autodesktop}\CYBER-JUMP"; Filename: "{app}\CYBER-JUMP.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CYBER-JUMP.exe"; Description: "{cm:LaunchProgram,CYBER-JUMP}"; Flags: nowait postinstall skipifsilent
