@echo off
setlocal

cd /d "%~dp0"

echo === p7m2pdf Windows build ===

REM Create / activate venv
if not exist ".venv" (
    echo Creating virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate.bat

REM Install dependencies
echo Installing dependencies...
pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller

REM Build
echo Building with PyInstaller...
pyinstaller --clean --noconfirm p7m2pdf.spec

echo.
echo Build complete!
echo   Folder: dist\p7m2pdf\
echo   Exe:    dist\p7m2pdf\p7m2pdf.exe
