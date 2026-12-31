@echo off
cd /d "%~dp0..\.."
start "" ".venv\Scripts\pythonw.exe" -m admin.accounts.admin_recovery
