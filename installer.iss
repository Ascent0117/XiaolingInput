#ifndef Payload
#define Payload "dist\XiaolingInput"
#endif
#define Assets "https://github.com/Ascent0117/XiaolingInput/releases/download/v0.10.0/"
[Setup]
ArchiveExtraction=auto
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
SolidCompression=yes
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

[CustomMessages]
zh.Standard=标准安装
en.Standard=Standard installation
zh.Custom=自定义安装
en.Custom=Custom installation
zh.Core=小聆输入法
en.Core=Xiaoling Input
zh.Qwen=千问 ASR（离线听写，下载 853 MB）
en.Qwen=Qwen ASR (offline dictation, 853 MB download)
zh.Editor=翻译与净化（下载 478 MB）
en.Editor=Translation and cleanup (478 MB download)
zh.Small=Whisper small（下载 448 MB）
en.Small=Whisper small (448 MB download)

[Types]
Name: "standard"; Description: "{cm:Standard}"
Name: "custom"; Description: "{cm:Custom}"; Flags: iscustom

[Components]
Name: "core"; Description: "{cm:Core}"; Types: standard custom; Flags: fixed
Name: "qwen"; Description: "{cm:Qwen}"; Types: standard custom; Flags: fixed
Name: "editor"; Description: "{cm:Editor}"
Name: "small"; Description: "{cm:Small}"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Components: core; Excludes: "\models\*,_internal\cuda\*,*.log,*.wav,settings.json"; Flags: ignoreversion recursesubdirs createallsubdirs

Source: "{src}\qwen3-asr.zip"; DestDir: "{app}"; Components: qwen; ExternalSize: 853430802; Hash: "e3de2419c29857b831b6fdd3fbfc545a6e78735f1804adc61f79044aa62e47cb"; Flags: external extractarchive recursesubdirs ignoreversion; Check: HasArchive('qwen3-asr')
Source: "{#Assets}qwen3-asr.zip"; DestName: "qwen3-asr.zip"; DestDir: "{app}"; Components: qwen; ExternalSize: 853430802; Hash: "e3de2419c29857b831b6fdd3fbfc545a6e78735f1804adc61f79044aa62e47cb"; Flags: external extractarchive recursesubdirs ignoreversion download; Check: not HasArchive('qwen3-asr')
Source: "{src}\cleanup.zip"; DestDir: "{app}"; Components: editor; ExternalSize: 478494078; Hash: "97c80f248bf6872a1efe4808ff318d644f7a8ade3c94cac814fe2e05bf576eba"; Flags: external extractarchive recursesubdirs ignoreversion; Check: HasArchive('cleanup')
Source: "{#Assets}cleanup.zip"; DestName: "cleanup.zip"; DestDir: "{app}"; Components: editor; ExternalSize: 478494078; Hash: "97c80f248bf6872a1efe4808ff318d644f7a8ade3c94cac814fe2e05bf576eba"; Flags: external extractarchive recursesubdirs ignoreversion download; Check: not HasArchive('cleanup')
Source: "{src}\small.zip"; DestDir: "{app}"; Components: small; ExternalSize: 448383879; Hash: "a52fe76445a00d2925ded69aa0229905aecd452d036befd9169645a44585ca5e"; Flags: external extractarchive recursesubdirs ignoreversion; Check: HasArchive('small')
Source: "{#Assets}small.zip"; DestName: "small.zip"; DestDir: "{app}"; Components: small; ExternalSize: 448383879; Hash: "a52fe76445a00d2925ded69aa0229905aecd452d036befd9169645a44585ca5e"; Flags: external extractarchive recursesubdirs ignoreversion download; Check: not HasArchive('small')

[Icons]
Name: "{autoprograms}\小聆输入法"; Filename: "{app}\XiaolingInput.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\小聆输入法"; Filename: "{app}\XiaolingInput.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\XiaolingInput.exe"; Description: "{cm:LaunchProgram,小聆输入法}"; Flags: nowait postinstall skipifsilent; Check: CanLaunch

[Code]
function HasArchive(Name: String): Boolean;
begin
  Result := FileExists(ExpandConstant('{src}\') + Name + '.zip');
end;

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
