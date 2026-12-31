@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -I -B scripts/deploy/deploy_model_api.py
if errorlevel 1 goto done
".venv\Scripts\python.exe" -I -B scripts\diagnostics\check_model_8030.py
:done
pause
