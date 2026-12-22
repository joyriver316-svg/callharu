@echo off
setlocal
cd /d "%~dp0"
title Answerly DEV - SSH
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -I -B scripts\dev_tunnel.py
if errorlevel 1 pause
