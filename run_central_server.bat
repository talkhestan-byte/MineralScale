@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Runtime is missing. Install the complete MineralScale base package first.
  pause
  exit /b 1
)
echo Starting MineralScale central server. Keep this window open.
"runtime\python.exe" "server\server.py"
pause
