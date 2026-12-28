@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto :verificar
call "%~dp0instalar.bat" /silencioso
if errorlevel 1 goto :falha
:verificar
".venv\Scripts\python.exe" -c "import openpyxl, PIL, requests, cryptography, segno, tzdata" >nul 2>&1
if not errorlevel 1 goto :abrir
call "%~dp0instalar.bat" /silencioso
if errorlevel 1 goto :falha
:abrir
start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0
:falha
pause
exit /b 1
