@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente .venv nao encontrado. Execute instalar.bat primeiro.
    exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean app.spec
exit /b %ERRORLEVEL%
