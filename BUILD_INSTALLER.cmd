@echo off
cd /d "%~dp0"
python packaging\prepare_vendor.py vendor
if errorlevel 1 exit /b 1
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -Compute CPU
pause
