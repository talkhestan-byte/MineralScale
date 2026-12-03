@echo off
setlocal
title MineralScale Central Server
cd /d "%~dp0"

echo ==========================================
echo       MINERALSCALE CENTRAL SERVER
echo ==========================================
echo.

REM Prefer the packaged standalone server. No Python installation is needed.
if exist "%~dp0MineralScaleServer.exe" (
    echo Starting packaged MineralScale server...
    echo Keep this window open while the server is running.
    echo Local test address: http://127.0.0.1:5000
    echo.
    "%~dp0MineralScaleServer.exe"
    echo.
    echo The server has stopped. Review the error message above.
    pause
    exit /b
)

REM Source-code fallback for developers or incomplete packages.
echo Standalone server executable was not found.
echo Trying to run the server from source using Python 3.8...
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Neither MineralScaleServer.exe nor Python Launcher py.exe was found.
    echo Use the complete MineralScale-Windows package, or install Python 3.8 64-bit.
    echo.
    pause
    exit /b 1
)

py -3.8 --version
if errorlevel 1 (
    echo ERROR: Python 3.8 was not found.
    echo Use the complete MineralScale-Windows package, or install Python 3.8 64-bit.
    echo.
    pause
    exit /b 1
)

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
echo Starting MineralScale server from source...
echo Keep this window open while the server is running.
echo Local test address: http://127.0.0.1:5000
echo.
py -3.8 "server\server.py"

echo.
echo The server has stopped. Review the error message above.
pause
