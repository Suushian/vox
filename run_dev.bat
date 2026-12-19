@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    py -3.11 -m venv .venv || py -3 -m venv .venv || goto :fail
)
call ".venv\Scripts\activate.bat"
python -m pip install -r requirements.txt --quiet || goto :fail
python run.py
exit /b 0

:fail
pause
exit /b 1
