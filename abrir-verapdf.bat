@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -m validador janela-verapdf || pause
