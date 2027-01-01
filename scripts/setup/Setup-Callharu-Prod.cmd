@echo off
cd /d "%~dp0..\.."
python scripts\deploy\deploy_prod.py --prod
exit /b %errorlevel%
