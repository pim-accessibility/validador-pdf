@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul || (echo Falta instalar o Python: https://www.python.org/downloads/ & if not defined CI pause & exit /b 1)
%PY% -m venv .venv || (if not defined CI pause & exit /b 1)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || (if not defined CI pause & exit /b 1)
if not exist local\pdf mkdir local\pdf
echo.
echo Instalado. Coloca os PDF em local\pdf e abre validar.bat
if not defined CI pause
