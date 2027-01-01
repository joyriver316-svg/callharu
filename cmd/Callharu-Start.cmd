@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "PYTHONUTF8=1"
if exist ".home\dev-active" (
    call "%~dp0Callharu-DEV.cmd"
    exit /b
)
".venv\Scripts\python.exe" -I -B ".home\control.py" start
if errorlevel 1 pause
