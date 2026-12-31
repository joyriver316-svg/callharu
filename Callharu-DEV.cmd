@echo off
setlocal
cd /d "%~dp0"
title Callharu DEV - SSH
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -I -B scripts\start\local\dev_tunnel.py
if errorlevel 1 pause
