@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Vox - building Windows executable
echo ============================================================

where py >nul 2>nul
if errorlevel 1 (
    echo [error] Python launcher "py" not found. Install Python 3.11+ from python.org
    echo         and make sure "Add python.exe to PATH" is checked.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment...
    py -3.11 -m venv .venv 2>nul || py -3 -m venv .venv || goto :fail
)

call ".venv\Scripts\activate.bat"

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip wheel --quiet || goto :fail
python -m pip install -r requirements.txt --quiet || goto :fail
python -m pip install "pyinstaller>=6.6" --quiet || goto :fail

echo [3/4] Packaging with PyInstaller...
python -m PyInstaller --noconfirm --clean vox.spec || goto :fail

echo [4/4] Done.
echo.
echo   Executable: %CD%\dist\Vox\Vox.exe
echo   Distribute the whole "dist\Vox" folder (not just the .exe).
echo.
pause
exit /b 0

:fail
echo.
echo [error] Build failed. Scroll up for the first error message.
pause
exit /b 1
