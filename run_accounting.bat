@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "MineralScale.exe" (
  echo MineralScale.exe was not found. Extract the complete Windows package first.
  pause
  exit /b 1
)
start "" "%~dp0MineralScale.exe" --office
