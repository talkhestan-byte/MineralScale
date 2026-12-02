@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "server\server.py" (
  echo server\server.py was not found.
  pause
  exit /b 1
)
py -3.11 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install dependencies. Install Python 3.11 first.
  pause
  exit /b 1
)
py -3.11 server\server.py
pause
