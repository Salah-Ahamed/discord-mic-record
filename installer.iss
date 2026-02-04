[Setup]
AppId={{6132A661-2D34-423B-9172-33A06B623E8C}}
AppName=VDV Discord Mic Recorder
AppVersion=1.0
AppPublisher=Salah Ahamed
DefaultDirName={autopf}\VDV Discord Mic Recorder
DefaultGroupName=VDV Discord Mic Recorder
AllowNoIcons=yes
OutputDir=.
OutputBaseFilename=VDV_Recorder_Setup
SetupIconFile=icon.ico
; This adds your icon to the Windows "Add/Remove Programs" list
UninstallDisplayIcon={app}\VDV Discord Mic Recorder.exe
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; IMPORTANT: Ensure this folder ACTUALLY exists after running build.bat
Source: "D:\Work\Projects for me\discord-record\dist\VDV Discord Mic Recorder\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\VDV Discord Mic Recorder"; Filename: "{app}\VDV Discord Mic Recorder.exe"; IconFilename: "{app}\icon.ico"; AppUserModelID: "salahahamed.discordmicrecorder.v1"
Name: "{autodesktop}\VDV Discord Mic Recorder"; Filename: "{app}\VDV Discord Mic Recorder.exe"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon; AppUserModelID: "salahahamed.discordmicrecorder.v1"

[Run]
Filename: "{app}\VDV Discord Mic Recorder.exe"; Description: "{cm:LaunchProgram,VDV Discord Mic Recorder}"; Flags: nowait postinstall skipifsilent