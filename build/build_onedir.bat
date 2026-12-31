@echo off
setlocal
cd /d "%~dp0.."

rem Confirm the intended interpreter before installing or building.
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install 64-bit Python 3.8 and retry.
  pause
  exit /b 1
)

python -c "import sys; assert sys.version_info[:2] == (3,8), 'Use Python 3.8'; assert sys.maxsize > 2**32, 'Use 64-bit Python'"
if errorlevel 1 (
  echo The active Python is not 64-bit Python 3.8.
  pause
  exit /b 1
)

rem Install only the pinned project dependencies. Do not upgrade pip here.
python -m pip install -r build\requirements.txt
if errorlevel 1 (
  echo Dependency installation failed.
  pause
  exit /b 1
)

rem Obtain the official Rclone binary if it is not already present.
if not exist third_party\rclone\rclone.exe (
  if not exist third_party\rclone mkdir third_party\rclone
  echo Downloading official Rclone v1.63.1 Windows AMD64 release...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing 'https://downloads.rclone.org/v1.63.1/rclone-v1.63.1-windows-amd64.zip' -OutFile 'third_party\rclone\rclone.zip'"
  if errorlevel 1 (
    echo Rclone download failed.
    pause
    exit /b 1
  )

  rem Use .NET ZipFile instead of Expand-Archive (not present in Windows 8.1 PowerShell 4).
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.IO.Compression.FileSystem; [System.IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path 'third_party\rclone\rclone.zip'), (Join-Path (Get-Location) 'third_party\rclone\extract'))"
  if errorlevel 1 (
    echo Rclone archive extraction failed.
    pause
    exit /b 1
  )

  for /r third_party\rclone\extract %%F in (rclone.exe) do copy /y "%%F" "third_party\rclone\rclone.exe" >nul
  if not exist third_party\rclone\rclone.exe (
    echo Could not locate rclone.exe in the downloaded archive.
    pause
    exit /b 1
  )
  del /q third_party\rclone\rclone.zip
  rmdir /s /q third_party\rclone\extract
)

if not exist assets\T2G_icon.ico (
  echo Missing app icon: assets\T2G_icon.ico
  pause
  exit /b 1
)
if not exist assets\Jarvis_appopen.wav (
  echo Missing startup sound: assets\Jarvis_appopen.wav
  pause
  exit /b 1
)
if not exist assets\Jarvis_Download.wav (
  echo Missing download sound: assets\Jarvis_Download.wav
  pause
  exit /b 1
)
if not exist third_party\rclone\rclone.exe (
  echo Missing bundled Rclone executable.
  pause
  exit /b 1
)

if exist build\work rmdir /s /q build\work
if exist dist\TorrentToGDrive rmdir /s /q dist\TorrentToGDrive

python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name TorrentToGDrive ^
  --icon assets\T2G_icon.ico ^
  --paths src ^
  --add-data "assets\T2G_icon.ico;." ^
  --add-data "assets\Jarvis_appopen.wav;." ^
  --add-data "assets\Jarvis_Download.wav;." ^
  --add-data "third_party\rclone\rclone.exe;third_party\rclone" ^
  --distpath dist --workpath build\work ^
  src\main.py
if errorlevel 1 (
  echo PyInstaller build failed. Review the messages above.
  pause
  exit /b 1
)

if not exist dist\TorrentToGDrive\TorrentToGDrive.exe (
  echo Build command finished but the expected EXE was not found.
  pause
  exit /b 1
)

echo Build complete: dist\TorrentToGDrive\TorrentToGDrive.exe
echo Keep the entire TorrentToGDrive folder, including _internal.
pause
