@echo off
rem Once: adds answerly.dplab.co.kr to the shared certificate and nginx. Run Setup-Answerly-Server.cmd first.
cd /d "%~dp0"
ssh -o StrictHostKeyChecking=yes dplab@1.234.5.214 "mkdir -p answerly-deploy"
if errorlevel 1 goto failed
git show HEAD:infra/setup-https.sh | ssh -o StrictHostKeyChecking=yes dplab@1.234.5.214 "cat > answerly-deploy/setup-https.sh"
if errorlevel 1 goto failed
ssh -t -o StrictHostKeyChecking=yes dplab@1.234.5.214 "sudo bash ~/answerly-deploy/setup-https.sh"
if errorlevel 1 goto failed
echo Answerly HTTPS configured.
pause
exit /b 0
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
