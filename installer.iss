; Inno Setup script -> installer\FastDM-Setup.exe  (free: https://jrsoftware.org/isinfo.php)
[Setup]
AppName=FastDM
AppVersion=1.2
DefaultDirName={autopf}\FastDM
DefaultGroupName=FastDM
OutputDir=installer
OutputBaseFilename=FastDM-Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
Name: "autostart"; Description: "Start FastDM with Windows (in the tray)"

[Files]
Source: "dist\FastDM.exe"; DestDir: "{app}"
Source: "dist\ffmpeg.exe"; DestDir: "{app}"; Flags: skipifsourcedoesntexist
Source: "extension\*"; DestDir: "{app}\extension"; Flags: recursesubdirs

[Icons]
Name: "{group}\FastDM"; Filename: "{app}\FastDM.exe"
Name: "{autodesktop}\FastDM"; Filename: "{app}\FastDM.exe"; Tasks: desktopicon
Name: "{userstartup}\FastDM"; Filename: "{app}\FastDM.exe"; Parameters: "--minimized"; Tasks: autostart

[Run]
Filename: "{app}\FastDM.exe"; Description: "Launch FastDM"; Flags: nowait postinstall skipifsilent
