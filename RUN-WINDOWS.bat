@echo off
title Networking Platform - local server
REM Double-click this file to start the platform on your computer.
REM First run: installs everything and loads demo data (needs internet, about 1 minute).

cd /d "%~dp0backend"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python is not installed.
  echo  Download it from https://www.python.org/downloads/
  echo  During setup, TICK "Add Python to PATH", then double-click this file again.
  echo.
  pause
  exit /b
)

if not exist ".venv\Scripts\activate.bat" (
  echo Setting up for the first time...
  python -m venv .venv
)
call ".venv\Scripts\activate.bat"

echo Installing / checking requirements...
python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo Could not install requirements. Check your internet connection.
  pause
  exit /b
)

set SECRET_KEY=local-dev-key-change-in-production
set OTP_DEV_MODE=1

if not exist "instance\network.db" (
  echo Loading demo data...
  flask --app wsgi seed-demo
)

echo.
echo ==============================================================
echo   Website:      http://localhost:5000
echo   Admin panel:  http://localhost:5000/admin
echo   Member app:   http://localhost:5000/app   (phone 9000000001)
echo   Login:        admin@example.com  /  ChangeMe123
echo.
echo   Keep this window open. Close it (or press Ctrl+C) to stop.
echo ==============================================================
echo.

REM Open the admin panel in the browser a few seconds after the server starts
start "" /b cmd /c "timeout /t 4 /nobreak >nul && start http://localhost:5000/admin"

flask --app wsgi run --host 0.0.0.0 --port 5000
pause
