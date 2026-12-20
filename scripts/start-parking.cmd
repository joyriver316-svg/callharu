@echo off
setlocal
pushd "%~dp0.."
set "PYTHONIOENCODING=utf-8"
echo Open http://127.0.0.1:8015 when startup completes
".venv\Scripts\python.exe" -B -m uvicorn labs.parking:app --host 127.0.0.1 --port 8015
if errorlevel 1 pause
popd
