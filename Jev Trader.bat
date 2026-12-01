@echo off
rem Abre Jev Trader. Doble clic aqui y listo.
title Jev Trader
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo.
  echo No encuentro Python en esta computadora.
  echo Instalalo desde https://www.python.org/downloads/ marcando "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Preparando el programa por primera vez. Esto tarda un par de minutos...
  python -m venv .venv
  if errorlevel 1 goto error
  .venv\Scripts\python.exe -m pip install --upgrade pip >nul 2>&1
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto error
)

rem Evita que Streamlit pida un correo la primera vez.
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" >nul 2>&1
  > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
  >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

echo.
echo Abriendo Jev Trader en tu navegador...
echo Para cerrarlo, cierra esta ventana negra.
echo.
.venv\Scripts\python.exe -m streamlit run app.py
goto fin

:error
echo.
echo No se pudo preparar el programa.
pause
exit /b 1

:fin
