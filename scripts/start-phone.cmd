@echo off
rem Runs the phone service on this PC (port 8017) for calls sent to /phone-dev/stream.
rem Then run scripts\Open-Answerly-DevPhone.cmd in another window.
setlocal
pushd "%~dp0.."
set "PYTHONIOENCODING=utf-8"
".venv\Scripts\python.exe" -B scripts\launch_phone.py
if errorlevel 1 pause
popd
