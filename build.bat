@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo No se encontro el entorno virtual .venv.
    echo Crea el entorno e instala requirements.txt antes de compilar.
    exit /b 1
)

echo Comprobando sintaxis...
"%PYTHON%" -m compileall -q app main.py
if errorlevel 1 (
    echo La comprobacion de sintaxis ha fallado.
    exit /b 1
)

echo Generando Detectoom.exe...
"%PYTHON%" -m PyInstaller --noconfirm --clean Detectoom.spec
if errorlevel 1 (
    echo La compilacion ha fallado.
    exit /b 1
)

if not exist "dist\Detectoom.exe" (
    echo No se genero dist\Detectoom.exe.
    exit /b 1
)

echo.
echo Compilacion completada:
echo   %~dp0dist\Detectoom.exe
echo.
exit /b 0
