@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting MineralScale...
if not exist "runtime\python.exe" (
  echo ERROR: runtime\python.exe was not found.
  echo Extract the complete base package and keep the runtime folder beside this file.
  pause
  exit /b 1
)
set PYTHONPATH=%~dp0
"runtime\python.exe" "main.py"
set APP_EXIT_CODE=%ERRORLEVEL%
echo.
echo MineralScale exited with code %APP_EXIT_CODE%.
echo If the window did not open, photograph or copy the error shown above.
pause
exit /b %APP_EXIT_CODE%
