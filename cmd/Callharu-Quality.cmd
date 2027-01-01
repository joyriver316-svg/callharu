@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
title Callharu Quality - Local 8033
set "CALLHARU_QUALITY_DEV="
set "CALLHARU_PRIVATE_APP="
set "CALLHARU_TEST="
".venv\Scripts\python.exe" -I -B scripts\start\local\quality_center.py
if errorlevel 1 pause
