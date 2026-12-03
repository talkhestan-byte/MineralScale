@echo off
setlocal
title MineralScale Central Server
cd /d "%~dp0"

echo ==========================================
echo       MINERALSCALE CENTRAL SERVER
echo ==========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python Launcher (py.exe) was not found.
    echo Install Python 3.8 64-bit and select "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

py -3.8 --version
if errorlevel 1 (
    echo ERROR: Python 3.8 was not found.
    echo Install Python 3.8 64-bit. Windows 7 is not supported by newer Python versions.
    echo.
    pause
    exit /b 1
)

echo.
echo Checking server packages...
py -3.8 -m pip install -r "server\requirements.txt"
if errorlevel 1 (
    echo.
    echo ERROR: Could not install server packages.
    echo Check your internet connection and Python 3.8 pip installation.
    echo.
    pause
    exit /b 1
)

echo.
echo Starting MineralScale server...
echo Keep this window open while the server is running.
echo Local test address: http://127.0.0.1:5000
echo.
py -3.8 "server\server.py"

echo.
echo The server has stopped. Review the error message above.
pause
