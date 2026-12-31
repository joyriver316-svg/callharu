@echo off
rem Opens the DEVELOPMENT server's management pages on this PC through an SSH tunnel: the only way
rem to register the first administrator. Afterwards sign in at https://admin-dev.callharu.kr/ instead.
rem The API test page and scripts\diagnostics\api_test.py also go through here (http://127.0.0.1:8017/api-test):
rem the public addresses each serve their own pages only, this one serves all of them.
rem Close this window to close the tunnel. Stop a local Callharu first: it uses the same port 8017.
start "" http://127.0.0.1:8017/
ssh -N -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:8017:127.0.0.1:8027 knowlearn@175.126.146.186
if errorlevel 1 pause
