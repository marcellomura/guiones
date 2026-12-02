@echo off
setlocal
title Bot de fila BOM - Quality Arena
cd /d "%~dp0"

set "PYEXE="
set "PYARGS="

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PYEXE=py"
  set "PYARGS=-3"
  goto run
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PYEXE=python"
  goto run
)

for %%V in (313 312 311 310 39 38) do if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if defined PYEXE goto run

echo.
echo  No encontre Python en esta PC. El bot lo necesita.
echo.
echo  Lo puedo instalar ahora con winget (viene con Windows 10 y 11). Tarda 1 o 2 minutos.
echo.
choice /c SN /n /m "  Instalar Python ahora? [S/N] "
if errorlevel 2 goto manual

winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  goto run
)
echo.
echo  Si se instalo bien, cerra esta ventana y volve a abrir INICIAR_EN_WINDOWS.bat
pause
exit /b 1

:manual
start "" "https://www.python.org/downloads/"
echo.
echo  Instala Python desde la pagina que se abrio (tilda "Add python.exe to PATH")
echo  y despues volve a abrir este archivo.
pause
exit /b 1

:run
"%PYEXE%" %PYARGS% fila_bom.py %*
echo.
pause
