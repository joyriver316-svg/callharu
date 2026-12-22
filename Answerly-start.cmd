@echo off
setlocal
set "PYTHONUTF8=1"
if exist "%~dp0.home\dev-active" (
    call "%~dp0Answerly-DEV.cmd"
    exit /b
)
"%~dp0.venv\Scripts\python.exe" -I -B "%~dp0.home\control.py" start
if errorlevel 1 pause
