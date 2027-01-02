@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Abre primeiro o instalar.bat & if not defined CI pause & exit /b 1)
set "ENTRADA=%~1"
if "%ENTRADA%"=="" set "ENTRADA=local\pdf"
echo Experimental: o PAC vai abrir e ser controlado sozinho, cerca de 15 segundos por PDF.
echo Até acabar, não mexas no rato nem no teclado. Guarda e fecha primeiro o que estiveres a fazer.
echo O texto que tiveres copiado (Ctrl+C) é substituído.
echo Cada relatório do PAC pode abrir no teu leitor de PDF: fecha-os no fim.
if not defined CI pause
if "%PERFIL%"=="" set "PERFIL=generico"
set "ABRIR=--abrir"
if defined CI set "ABRIR="
.venv\Scripts\python.exe -m validador validar "%ENTRADA%" --perfil %PERFIL% --correr-pac %ABRIR%
if not defined CI pause
