@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Primero debes ejecutar instalar.bat
    pause
    exit /b 1
)
.venv\Scripts\python.exe app.py
if errorlevel 1 (
    echo.
    echo GestuCam se cerro debido a un error. Revisa el mensaje anterior.
    pause
)
