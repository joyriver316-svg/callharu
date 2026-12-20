$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Install the Answerly Python environment first.' }
if (Get-NetTCPConnection -LocalPort 8020 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 8020 is already in use. Check http://127.0.0.1:8020/'
}
Start-Process -FilePath $python -WorkingDirectory $root -ArgumentList '-B -m uvicorn portal.answerly_portal:app --host 127.0.0.1 --port 8020 --no-access-log' -WindowStyle Hidden -RedirectStandardError (Join-Path $root 'portal-server.log') -PassThru | Select-Object Id
