@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3.8 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install dependencies.
  pause
  exit /b 1
)
py -3.8 main.py
if errorlevel 1 pause
