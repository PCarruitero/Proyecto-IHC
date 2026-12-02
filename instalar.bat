@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo             INSTALADOR DE GESTUCAM
echo ================================================
echo.
where py >nul 2>nul
if %errorlevel%==0 (
    set PYTHON=py
) else (
    set PYTHON=python
)
%PYTHON% --version
if errorlevel 1 (
    echo ERROR: Python no esta instalado o no esta agregado al PATH.
    echo Instala Python 3.10 a 3.13 desde https://www.python.org/downloads/
    echo Marca la opcion "Add Python to PATH" durante la instalacion.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    %PYTHON% -m venv .venv
    if errorlevel 1 goto error
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto error
python -m pip install -r requirements.txt
if errorlevel 1 goto error
python download_model.py
if errorlevel 1 goto error
echo.
echo Instalacion completada. Ahora ejecuta ejecutar.bat.
pause
exit /b 0
:error
echo.
echo Ocurrio un error durante la instalacion. Revisa los mensajes anteriores.
pause
exit /b 1
