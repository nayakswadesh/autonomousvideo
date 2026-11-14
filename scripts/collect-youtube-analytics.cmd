@echo off
setlocal
cd /d "%~dp0\.."
if not exist ".venv\Scripts\studio.exe" (
  echo Autonomous Studio virtual environment was not found.
  exit /b 1
)
if not exist "projects\runtime" mkdir "projects\runtime"
".venv\Scripts\studio.exe" --root "projects\live" collect-youtube-analytics >> "projects\runtime\youtube-analytics-collector.log" 2>&1
exit /b %errorlevel%
