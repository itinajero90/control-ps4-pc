@echo off
rem Busca Python solo en el PATH, nunca en esta carpeta.
set "NoDefaultCurrentDirectoryInExePath=1"
where $PATH:pythonw.exe >nul 2>nul
if errorlevel 1 (
  echo Falta Python. Descargalo de https://www.python.org/downloads/ y vuelve a abrir este instalador.
  pause
  exit /b 1
)
cd /d "%SystemRoot%"
start "" pythonw.exe "%~dp0instalador\instalar.py"
