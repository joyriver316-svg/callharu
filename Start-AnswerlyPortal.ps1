$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Install the Answerly Python environment first.' }
if (Get-NetTCPConnection -LocalPort 8020 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 8020 is already in use. Check http://127.0.0.1:8020/'
}
Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -ArgumentList '-B -m uvicorn answerly_portal:app --host 127.0.0.1 --port 8020 --no-access-log' -WindowStyle Hidden -RedirectStandardError (Join-Path $PSScriptRoot 'portal-server.log') -PassThru | Select-Object Id
