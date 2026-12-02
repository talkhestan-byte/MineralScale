@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "MineralScaleServer.exe" (
  echo MineralScaleServer.exe was not found. Extract the complete Windows ZIP package.
  pause
  exit /b 1
)
start "MineralScale Central Server" "%~dp0MineralScaleServer.exe"
