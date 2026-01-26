[Setup]
AppName=HEIC to JPEG Converter
AppVersion=1.0.0
AppPublisher=HEIC Converter
AppPublisherURL=https://github.com/heic-converter
AppSupportURL=https://github.com/heic-converter
DefaultDirName={localappdata}\HEIC to JPEG Converter
DefaultGroupName=HEIC to JPEG Converter
DisableProgramGroupPage=no
OutputDir=..\installer_out
OutputBaseFilename=HEIC-to-JPEG-Setup
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\HEIC to JPEG Converter.exe
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Files]
Source: "..\dist\HEIC to JPEG Converter\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{userdesktop}\HEIC to JPEG Converter"; Filename: "{app}\HEIC to JPEG Converter.exe"; IconFilename: "{app}\HEIC to JPEG Converter.exe"; Tasks: desktopicon
Name: "{group}\HEIC to JPEG Converter"; Filename: "{app}\HEIC to JPEG Converter.exe"; IconFilename: "{app}\HEIC to JPEG Converter.exe"
Name: "{group}\Uninstall HEIC to JPEG Converter"; Filename: "{uninstallexe}"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checked

[Run]
Filename: "{app}\HEIC to JPEG Converter.exe"; Description: "Launch HEIC to JPEG Converter"; Flags: nowait postinstall skipifsilent
