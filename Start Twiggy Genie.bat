@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File ".\start_windows.ps1"
if errorlevel 1 echo Startup failed. Read the message above.
pause
