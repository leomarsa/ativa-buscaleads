@echo off
setlocal
cd /d "%~dp0"
title AtivaBuscaLEADs - Gerar instalador
set "PY=.venv\Scripts\python.exe"
set "SETUP=dist\installer\AtivaBuscaLEADs-Setup-x64.exe"

set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo Inno Setup nao encontrado. Instale pelo site https://jrsoftware.org/isdl.php
    goto :falha
)

echo [1/3] Instalando dependencias...
if not exist "%PY%" call "%~dp0instalar.bat" /silencioso
if not exist "%PY%" goto :falha
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt -r requirements-build.txt
if errorlevel 1 goto :falha

echo [2/3] Gerando executavel...
call "%~dp0build_exe.bat"
if errorlevel 1 goto :falha

echo [3/3] Gerando instalador...
set "APP_VERSION="
for /f "tokens=3" %%V in ('findstr /B /C:"VERSAO = " main.py') do set "APP_VERSION=%%~V"
if not defined APP_VERSION (
    echo Nao foi possivel identificar a versao em main.py.
    goto :falha
)
if exist "%SETUP%" del "%SETUP%"
"%ISCC%" /Q "/DAppVersion=%APP_VERSION%" "%~dp0installer.iss"
if errorlevel 1 goto :falha
if not exist "%SETUP%" goto :falha
echo.
echo Versao %APP_VERSION% pronta em:
echo "%~dp0%SETUP%"
if not "%~1"=="/silencioso" pause
exit /b 0

:falha
echo.
echo O instalador nao foi gerado. Verifique as mensagens acima.
if not "%~1"=="/silencioso" pause
exit /b 1
