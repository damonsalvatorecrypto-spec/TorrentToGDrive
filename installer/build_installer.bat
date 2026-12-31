@echo off
setlocal
cd /d "%~dp0"
if not exist ..\dist\TorrentToGDrive\TorrentToGDrive.exe (
  echo Build the application first using build\build_onedir.bat.
  pause
  exit /b 1
)
where ISCC.exe >nul 2>nul
if errorlevel 1 (
  echo Inno Setup compiler ISCC.exe was not found. Install a Windows 8.1-compatible Inno Setup release.
  pause
  exit /b 1
)
ISCC.exe T2G_Setup.iss
if errorlevel 1 (
  echo Installer compilation failed.
  pause
  exit /b 1
)
echo Installer created in release folder.
pause
