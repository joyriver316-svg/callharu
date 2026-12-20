@echo off
setlocal
pushd "%~dp0.."
set "PYTHONIOENCODING=utf-8"
echo Open http://127.0.0.1:8016 when startup completes
".venv\Scripts\python.exe" -B -m uvicorn admin.parking_live:app --host 127.0.0.1 --port 8016
if errorlevel 1 pause
popd
