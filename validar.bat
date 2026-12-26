@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Abre primeiro o instalar.bat & if not defined CI pause & exit /b 1)
set "ENTRADA=%~1"
if "%ENTRADA%"=="" set "ENTRADA=local\pdf"
if "%PERFIL%"=="" set "PERFIL=generico"
set "ABRIR=--abrir"
if defined CI set "ABRIR="
.venv\Scripts\python.exe -m validador validar "%ENTRADA%" --perfil %PERFIL% %ABRIR%
if not defined CI pause
