@echo off
rem Local dev launcher for Windows: creates .venv on first run, then starts the app.
setlocal
cd /d "%~dp0"

set "PY=py -3.11"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (
  echo Python 3.11 is required: https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  %PY% -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat

if not exist .venv\.requirements.stamp (
  echo Installing dependencies, first run can take a few minutes...
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt || (pause & exit /b 1)
  echo done> .venv\.requirements.stamp
)

python main.py %*
endlocal
