@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY="
if defined VALIDADOR_PYTHON (set PY="%VALIDADOR_PYTHON%" & goto python)
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul || (echo Falta o Python 3.10 ou superior: https://www.python.org/downloads/ & (if not defined CI pause) & exit /b 1)
:python
%PY% -m venv .venv || ((if not defined CI pause) & exit /b 1)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || ((if not defined CI pause) & exit /b 1)
rem Se o Python mudou de versão, as bibliotecas antigas não abrem: recomeça o ambiente.
.venv\Scripts\python.exe -c "import pikepdf, pdfplumber" >nul 2>nul && goto ferramentas
%PY% -m venv --clear .venv || ((if not defined CI pause) & exit /b 1)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt  || ((if not defined CI pause) & exit /b 1)
:ferramentas
.venv\Scripts\python.exe instalar_ferramentas.py || ((if not defined CI pause) & exit /b 1)
if not exist local\pdf mkdir local\pdf
.venv\Scripts\python.exe atalho.py
if defined CI goto fim
if exist "%LOCALAPPDATA%\PAC\PAC.exe" (echo PAC: já instalado. & goto fim)
echo.
echo PAC: gratuito, da axes4, com licença própria. Ler antes de aceitar:
echo https://pac.pdf-accessibility.org/en/resources/general-terms/end-user-license-agreement
choice /c SN /m "Aceitas a licença e queres instalar o PAC"
if errorlevel 2 goto fim
winget install --id axes4.PAC --exact || echo Não foi possível. Transferir em https://pac.pdf-accessibility.org/en/download
:fim
echo.
echo Instalado. Coloca os PDF em local\pdf e abre validar.bat. Com o PAC, podes abrir validar-com-pac.bat
if not defined CI pause
exit /b 0
