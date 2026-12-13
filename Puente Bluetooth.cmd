@echo off
rem Busca Python solo en el PATH, nunca en esta carpeta.
set "NoDefaultCurrentDirectoryInExePath=1"
cd /d "%SystemRoot%"
python.exe "%~dp0puente\puente.py"
pause
