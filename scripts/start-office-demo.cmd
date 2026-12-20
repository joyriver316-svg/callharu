@echo off
setlocal
pushd "%~dp0.."

set "PYTHONIOENCODING=utf-8"
set "HF_HUB_DISABLE_XET=1"
set "HF_HUB_DOWNLOAD_TIMEOUT=60"
set "VENV=.venv-office"
set "PORT=8001"

if not exist "%VENV%\Scripts\python.exe" (
    py -3.13 -m venv "%VENV%"
    if errorlevel 1 goto setup_failed
)

"%VENV%\Scripts\python.exe" -c "import fastapi, uvicorn, sherpa_onnx, supertonic, webrtcvad, tzdata, faster_whisper, pypdf, sentencepiece, grpc, labs.nest_pb2_grpc" >nul 2>&1
if errorlevel 1 (
    "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto setup_failed
)

echo Open http://127.0.0.1:%PORT% after the server is ready.
"%VENV%\Scripts\python.exe" -B -m uvicorn labs.app:app --host 127.0.0.1 --port %PORT%
set "result=%errorlevel%"
popd
exit /b %result%

:setup_failed
echo Setup failed. Check the error above, then run scripts\start-office-demo.cmd again.
pause
popd
exit /b 1
