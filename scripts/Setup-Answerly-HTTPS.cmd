@echo off
rem Once: installs the dplab.co.kr certificate uploaded to ~/answerly-cert and connects nginx.
rem Asks for the server's sudo password to place the certificate.
cd /d "%~dp0.."
git show HEAD:infra/setup-nginx.sh | ssh -o StrictHostKeyChecking=yes knowlearn@175.126.146.186 "mkdir -p answerly && cat > answerly/setup-nginx.sh"
if errorlevel 1 goto failed
ssh -t -o StrictHostKeyChecking=yes knowlearn@175.126.146.186 "bash ~/answerly/setup-nginx.sh"
if errorlevel 1 goto failed
echo Answerly HTTPS configured.
pause
exit /b 0
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
