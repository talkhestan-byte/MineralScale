@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Runtime is missing. Install the complete MineralScale base package first.
  pause
  exit /b 1
)
echo Close MineralScale and the central server before continuing.
pause
"runtime\python.exe" "updater.py"
if errorlevel 1 (
  echo Update failed. Your local database and settings were not included in the update.
  pause
  exit /b 1
)
echo.
echo Update complete. Start the application normally.
pause
