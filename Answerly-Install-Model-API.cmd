@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -I -B -c "import runpy,sys;sys.path.insert(0,'scripts');runpy.run_module('deploy_model_api',run_name='__main__')"
if errorlevel 1 goto done
".venv\Scripts\python.exe" -I -B scripts\check_model_8030.py
:done
pause
