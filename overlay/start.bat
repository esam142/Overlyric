@echo off
rem Starts the lyrics overlay window (needs the companion running: companion\start.bat).
cd /d "%~dp0"
if not exist node_modules\electron\dist\electron.exe (
  echo Installing the overlay window, one time only...
  call npm install --no-audit --no-fund || goto :nonode
)
start "" "node_modules\electron\dist\electron.exe" .
exit /b
:nonode
echo Node.js is needed: https://nodejs.org/
pause
