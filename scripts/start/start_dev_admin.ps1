$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot)
& "$root\.venv\Scripts\python.exe" -I -B "$root\.home\control.py" check
if ($LASTEXITCODE -ne 0) { throw 'Development portal failed to start' }
Write-Output 'http://127.0.0.1:8030/admin'
