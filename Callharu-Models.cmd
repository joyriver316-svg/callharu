@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -I -B scripts\start\local\model_link.py
if errorlevel 1 pause
