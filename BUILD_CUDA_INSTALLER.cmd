@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -Compute CUDA
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (echo Build failed. See build.log.) else (echo Installer created in dist.)
pause
exit /b %RESULT%
