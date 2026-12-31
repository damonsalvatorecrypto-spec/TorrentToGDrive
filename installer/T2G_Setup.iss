
#define MyAppName "Torrent to GDrive"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Torrent to GDrive"
#define MyAppExeName "TorrentToGDrive.exe"

#define WinFspUrl "https://github.com/winfsp/winfsp/releases/download/v2.2/winfsp-2.2.26323.msi"
#define WinFspFile "winfsp-2.2.26323.msi"
#define WinFspSHA256 "36ce01f9eedbbe6842b7fb4bedc79d7d4f71983e8aceb6877b46a07b331c7e19"

[Setup]
AppId={{A61C87C0-9B4E-47B0-8A4C-2A7E77D31C11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\TorrentToGDrive
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=no
UsePreviousAppDir=yes
OutputDir=..\release
OutputBaseFilename=TorrentToGDrive_Setup_v{#MyAppVersion}
SetupIconFile=..\assets\T2G_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes
RestartApplications=no
Uninstallable=yes
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\TorrentToGDrive\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Torrent to GDrive"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Torrent to GDrive"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Torrent to GDrive"; Flags: nowait postinstall skipifsilent

[Code]

function IsWinFspInstalled(): Boolean;
var
  InstallDir: String;
begin
  Result := RegQueryStringValue(
    HKLM32,
    'SOFTWARE\WinFsp',
    'InstallDir',
    InstallDir
  );
end;

function InitializeSetup(): Boolean;
var
  MsiPath: String;
  ResultCode: Integer;
begin
  Result := False;

  if not IsWin64 then
  begin
    MsgBox(
      'Torrent to GDrive requires 64-bit Windows.',
      mbError,
      MB_OK
    );
    Exit;
  end;

  if not IsWinFspInstalled() then
  begin
    if MsgBox(
      'WinFsp is required for Google Drive mounting.' + #13#10 + #13#10 +
      'WinFsp was not detected on this computer.' + #13#10 + #13#10 +
      'Would you like the installer to download and install WinFsp from its official source now?',
      mbConfirmation,
      MB_YESNO
    ) <> IDYES then
    begin
      MsgBox(
        'Installation cancelled. WinFsp is required to use Google Drive mounting.',
        mbInformation,
        MB_OK
      );
      Exit;
    end;

    try
      MsiPath := ExpandConstant('{tmp}\{#WinFspFile}');

      MsgBox(
        'Downloading the official WinFsp installer. Please wait.',
        mbInformation,
        MB_OK
      );

      DownloadTemporaryFile(
        '{#WinFspUrl}',
        '{#WinFspFile}',
        '{#WinFspSHA256}',
        nil
      );

      MsiPath := ExpandConstant('{tmp}\{#WinFspFile}');

    except
  MsgBox(
    'WinFsp could not be downloaded or its SHA-256 verification failed.' + #13#10 +
    GetExceptionMessage() + #13#10 +
    'Please check your internet connection and try again.',
    mbError,
    MB_OK
  );
  Exit;
end;

    if not Exec(
      ExpandConstant('{sys}\msiexec.exe'),
      '/i "' + MsiPath + '" /qn /norestart',
      '',
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    ) then
    begin
      MsgBox(
        'Unable to start the WinFsp installer.',
        mbError,
        MB_OK
      );
      Exit;
    end;

    if (ResultCode <> 0) and (ResultCode <> 3010) then
    begin
      MsgBox(
        'WinFsp installation failed.' + #13#10 +
        'Windows Installer exit code: ' + IntToStr(ResultCode),
        mbError,
        MB_OK
      );
      Exit;
    end;

    if not IsWinFspInstalled() then
    begin
      MsgBox(
        'WinFsp installation could not be verified.' + #13#10 + #13#10 +
        'Please restart Windows if requested, then run the T2G installer again.',
        mbError,
        MB_OK
      );
      Exit;
    end;

    MsgBox(
      'WinFsp has been installed successfully.',
      mbInformation,
      MB_OK
    );
  end;

  Result := True;
end;
