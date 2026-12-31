#ifndef Payload
#define Payload "dist\XiaolingInput"
#endif
[Setup]
AppId=Ascent0117.XiaolingInput
AppName=小聆输入法
AppVersion=1.0
AppPublisher=Ascent0117
AppPublisherURL=https://github.com/Ascent0117/XiaolingInput
AppSupportURL=https://github.com/Ascent0117/XiaolingInput/issues
DefaultDirName={localappdata}\Programs\XiaolingInput
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=Xiaoling-1.0-Setup-x64
SetupIconFile=host\xiaoling.ico
UninstallDisplayIcon={app}\XiaolingInput.exe
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ShowLanguageDialog=auto
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=1.0.0.0
VersionInfoTextVersion=1.0
VersionInfoProductTextVersion=1.0

[Languages]
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Excludes: "\models\*,\_internal\cuda\*,*.log,*.wav,settings.json"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\models\qwen3-asr\*"; DestDir: "{app}\models\qwen3-asr"; Flags: ignoreversion recursesubdirs
Source: "{#Payload}\models\cleanup\*"; DestDir: "{app}\models\cleanup"; Flags: ignoreversion recursesubdirs
Source: "{#Payload}\_internal\cuda\*"; DestDir: "{app}\_internal\cuda"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\小聆输入法"; Filename: "{app}\XiaolingInput.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\小聆输入法"; Filename: "{app}\XiaolingInput.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\XiaolingInput.exe"; Description: "{cm:LaunchProgram,小聆输入法}"; Flags: nowait postinstall skipifsilent; Check: CanLaunch

[Code]
function CanLaunch: Boolean;
begin
  Result := not CheckForMutexes('Local\VoiceBridge_SingleInstance_v1');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Cmd: String;
begin
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'VoiceBridge', Cmd) then
      if Pos(Uppercase(ExpandConstant('{app}\XiaolingInput.exe')), Uppercase(Cmd)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'VoiceBridge');
end;
