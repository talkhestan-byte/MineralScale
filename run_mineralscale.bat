@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "MineralScale.exe" (
  echo MineralScale.exe was not found. Download the Windows build artifact from GitHub Actions and extract it here.
  pause
  exit /b 1
)
start "" "%~dp0MineralScale.exe"
