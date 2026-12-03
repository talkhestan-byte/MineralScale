@echo off
setlocal
title MineralScale Central Server
cd /d "%~dp0"

echo ==========================================
echo       MINERALSCALE CENTRAL SERVER
echo ==========================================
echo.

if not exist "%~dp0MineralScaleServer.exe" (
    echo ERROR: MineralScaleServer.exe was not found.
    echo Please download and extract the complete MineralScale-Windows package.
    echo Python installation is not required or supported by this launcher.
    echo.
    pause
    exit /b 1
)

echo Starting MineralScale central server...
echo Keep this window open while the server is running.
echo Local test address: http://127.0.0.1:5000
echo.
"%~dp0MineralScaleServer.exe"

echo.
echo The server has stopped. Review the error message above.
pause
