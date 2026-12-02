@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Primero debes ejecutar instalar.bat
    pause
    exit /b 1
)
.venv\Scripts\python.exe diagnostico_camara.py
if errorlevel 1 (
    echo.
    echo El diagnostico termino con un error.
    pause
)
