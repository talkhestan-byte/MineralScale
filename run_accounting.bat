@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Runtime is missing. Install the complete MineralScale base package first.
  pause
  exit /b 1
)
set PYTHONPATH=%~dp0
"runtime\python.exe" "main.py" --office
