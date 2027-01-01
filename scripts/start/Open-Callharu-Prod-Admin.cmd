@echo off
echo Keep this window open and visit http://127.0.0.1:8017/admin
ssh -N -i "%USERPROFILE%\.ssh\callharu_prod" -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:8017:127.0.0.1:8017 callharu@175.126.123.181
if errorlevel 1 pause
