$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if(Get-NetTCPConnection -State Listen -LocalPort 8022 -ErrorAction SilentlyContinue){throw 'Port 8022 in use'}
Start-Process -WindowStyle Hidden -WorkingDirectory $root -FilePath (Join-Path $root '.venv\Scripts\python.exe') -ArgumentList '-B -m portal.booking_demo' -RedirectStandardError (Join-Path $root 'data\booking-demo.log') -PassThru | Select-Object Id