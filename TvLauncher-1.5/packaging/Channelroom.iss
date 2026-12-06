#define Repo "https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC"
#define Support Repo + "/issues/new"
[Setup]
AppId=Channelroom.TVLauncher
AppName=Channelroom
AppVersion=1.0.0
AppSupportURL={#Support}
AppUpdatesURL={#Repo}/releases
DefaultDirName={localappdata}\Programs\Channelroom
DisableDirPage=no
DefaultGroupName=Channelroom
PrivilegesRequired=lowest
MinVersion=10.0.19041
ArchitecturesAllowed=x64compatible
WizardStyle=modern
OutputBaseFilename=Channelroom-Setup-x64
SetupLogging=yes
InfoBeforeFile=Requirements.txt
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "__pycache__\*,*.pyc"
Source: "MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy
[Icons]
Name: "{group}\Channelroom"; Filename: "{app}\Channelroom.exe"
Name: "{userdesktop}\Channelroom"; Filename: "{app}\Channelroom.exe"; Tasks: desktopicon
[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\Channelroom"
Type: filesandordirs; Name: "{localappdata}\Channelroom"
[Registry]
Root: HKCU; Subkey: "Software\Channelroom\ReleaseCheck"; Flags: dontcreatekey uninsdeletekey
[Code]
function HasWebView2: Boolean;
var Names: TArrayOfString; I: Integer; Name, Version, Key: String; Root: Integer; J: Integer;
begin
  Result := False;
  for J := 0 to 1 do begin
    if J = 0 then Root := HKCU else Root := HKLM32;
    if RegGetSubkeyNames(Root, 'Software\Microsoft\EdgeUpdate\Clients', Names) then
      for I := 0 to GetArrayLength(Names)-1 do begin
        Key := 'Software\Microsoft\EdgeUpdate\Clients\' + Names[I];
        if RegQueryStringValue(Root, Key, 'name', Name) and
           (Pos('webview2', Lowercase(Name)) > 0) and
           RegQueryStringValue(Root, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0') then begin
          Result := True;
          Exit;
        end;
      end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  Result := '';
  if HasWebView2 then Exit;
  WizardForm.PreparingLabel.Caption := 'Installing Microsoft Edge WebView2 Runtime…';
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code) or not HasWebView2 then
    Result := Format('WebView2 setup failed (code %d). Check your internet connection and retry. Support: {#Support}', [UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\Channelroom"
Type: filesandordirs; Name: "{localappdata}\Channelroom"
[Registry]
Root: HKCU; Subkey: "Software\Channelroom\ReleaseCheck"; Flags: dontcreatekey uninsdeletekey
[Code]);
end;
