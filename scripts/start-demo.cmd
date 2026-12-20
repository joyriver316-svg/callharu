@echo off
setlocal
pushd "%~dp0.."
set "PYTHONIOENCODING=utf-8"
set "HF_HUB_DISABLE_XET=1"
set "HF_HUB_DOWNLOAD_TIMEOUT=60"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto setup_failed
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, sherpa_onnx, supertonic, webrtcvad, tzdata, faster_whisper, pypdf, sentencepiece" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto setup_failed
)
if not exist ".models\voice-v3-ready" (
    ".venv\Scripts\python.exe" -B -m shared.setup_models
    if errorlevel 1 goto setup_failed
    type nul > ".models\voice-v3-ready"
)
if not exist ".models\policy-fast-ready" (
    ".venv\Scripts\python.exe" -B -m shared.setup_policy
    if errorlevel 1 goto setup_failed
    type nul > ".models\policy-fast-ready"
)
if exist "reference_voice.mp3" (
    ".venv\Scripts\python.exe" -B -m shared.reference_voice
    if errorlevel 1 goto setup_failed
)
echo Open http://127.0.0.1:8000 after the server is ready.
".venv\Scripts\python.exe" -B -m uvicorn labs.app:app --host 127.0.0.1 --port 8000
set "result=%errorlevel%"
popd
exit /b %result%

:setup_failed
echo Setup failed. Check the error above, then run scripts\start-demo.cmd again.
pause
popd
exit /b 1

