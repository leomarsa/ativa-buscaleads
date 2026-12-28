@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title AtivaBuscaLEADs - Instalacao
echo ==================================================
echo   AtivaBuscaLEADs - instalacao
echo ==================================================
echo.

if exist ".venv\Scripts\python.exe" goto :dependencias

set "PY="
py -3 -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto :criar
python -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :criar
echo E necessario Python 3.10 ou superior com Tkinter.
echo Instale pelo site https://www.python.org/downloads/ e mantenha marcada a opcao tcl/tk.
if not "%~1"=="/silencioso" pause
exit /b 1

:criar
echo Criando ambiente virtual em .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :falha

:dependencias
echo Instalando dependencias ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto :falha
echo.
echo Instalacao concluida. Use iniciar.bat para abrir o AtivaBuscaLEADs.
if not "%~1"=="/silencioso" pause
exit /b 0

:falha
echo.
echo A instalacao falhou. Verifique a conexao com a internet e as mensagens acima.
if not "%~1"=="/silencioso" pause
exit /b 1
