@echo off
rem Starts StudyMate on this computer. Close both windows to stop it.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo The packages are missing. See "Run it locally" in README.md.
  pause
  exit /b 1
)
.venv\Scripts\python.exe manage.py migrate
if errorlevel 1 (
  echo StudyMate could not start. Is MySQL running?
  pause
  exit /b 1
)
start "StudyMate reminders" /min .venv\Scripts\python.exe manage.py send_reminders --every 60
start "" http://localhost:8000
.venv\Scripts\python.exe manage.py runserver
pause
