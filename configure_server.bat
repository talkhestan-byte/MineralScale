@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "ConfigureMineralScaleServer.exe" (
  echo ConfigureMineralScaleServer.exe was not found. Extract the complete Windows ZIP package.
  pause
  exit /b 1
)
"%~dp0ConfigureMineralScaleServer.exe"
pause
