@echo off
setlocal
set "PYTHONUTF8=1"
if exist "%~dp0.home\dev-active" (
    "%~dp0.venv\Scripts\python.exe" -I -B "%~dp0scripts\start\local\dev_tunnel.py" --stop
    exit /b
)
"%~dp0.venv\Scripts\python.exe" -I -B "%~dp0.home\control.py" stop
if errorlevel 1 pause
