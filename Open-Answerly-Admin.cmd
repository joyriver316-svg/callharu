@echo off
rem Opens the server's management pages on this PC through an SSH tunnel: the only way to register
rem the first administrator. Afterwards sign in at https://answerly.dplab.co.kr/ instead.
rem Close this window to close the tunnel. Stop a local Answerly first: it uses the same port 8017.
start "" http://127.0.0.1:8017/
ssh -N -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:8017:127.0.0.1:8017 knowlearn@175.126.146.186
if errorlevel 1 pause
