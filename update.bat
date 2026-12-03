@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo MineralScale incremental updater
echo.
echo Close MineralScale and the central server before continuing.
pause
set "ZIP=%TEMP%\MineralScale-Update.zip"
set "URL=https://github.com/talkhestan-byte/MineralScale/releases/download/latest-update/MineralScale-Update.zip"
echo Downloading the small application update...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-WebRequest -UseBasicParsing -Uri '%URL%' -OutFile '%ZIP%'; Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%~dp0' -Force; Write-Host 'Update installed.' -ForegroundColor Green } catch { Write-Host $_ -ForegroundColor Red; exit 1 }"
if errorlevel 1 (
  echo Update failed. Existing data files were not included in the update package.
  pause
  exit /b 1
)
del "%ZIP%" >nul 2>&1
echo.
echo Update complete. Start the application normally.
pause
