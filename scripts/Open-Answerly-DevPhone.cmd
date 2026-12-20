@echo off
rem Receives on this PC the calls KAT sends to wss://answerly.dplab.co.kr/phone-dev/stream, through
rem an SSH connection to the server. No firewall or router port is opened. Start Answerly on this
rem PC first, with the KAT signing secret (CG_KAT_SECRET). Close this window to stop.
rem   scripts\Open-Answerly-DevPhone.cmd [local port, default 8017]
cd /d "%~dp0.."
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
"%PY%" -B infra\dev_agent.py %*
pause
