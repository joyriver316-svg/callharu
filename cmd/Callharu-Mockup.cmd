@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo Callharu TALK / Store preview - http://127.0.0.1:8043/
"%PY%" -B labs\mockup\server.py --preview
if errorlevel 1 pause
