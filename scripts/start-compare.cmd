@echo off
setlocal
pushd "%~dp0.."
set "PYTHONIOENCODING=utf-8"
".venv\Scripts\python.exe" -B scripts\launch_compare.py
if errorlevel 1 pause
popd
