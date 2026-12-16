@echo off
cd /d "%~dp0"
py -3 -c "import winrt.windows.media.control" 2>nul || (
  echo Installing Windows media packages, one time only...
  py -3 -m pip install -r requirements.txt || goto :nopython
)
py -3 lyrics_companion.py %*
pause
exit /b
:nopython
echo Python 3 is needed: https://www.python.org/downloads/  (tick "Add python.exe to PATH")
pause
