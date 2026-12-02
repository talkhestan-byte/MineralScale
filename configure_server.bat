@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3.11 -m client.configure_server
if errorlevel 1 pause
