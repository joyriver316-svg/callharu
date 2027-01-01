@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PYTHONUTF8=1"
if exist ".home\dev-active" (
    ".venv\Scripts\python.exe" -I -B "scripts\start\local\dev_tunnel.py" --stop
    exit /b
)
".venv\Scripts\python.exe" -I -B ".home\control.py" stop
if errorlevel 1 pause
