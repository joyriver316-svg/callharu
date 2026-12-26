@echo off
rem Once: sends the callharu.kr certificate in ssl\ to the server and connects the four development
rem addresses (dev, app-dev, admin-dev, tel-dev) to nginx. No sudo. Already done on 2026-12-26:
rem run it again only to renew the certificate or to restore the configuration file.
rem Sends the last commit's infra/setup-nginx.sh: commit first.
cd /d "%~dp0.."
set HOST=knowlearn@175.126.146.186
set OPT=-o StrictHostKeyChecking=yes
ssh %OPT% %HOST% "test -s project/config/nginx/conf.d/callharu-ssl/callharu.kr.crt"
if not errorlevel 1 goto connect
if not exist ssl\*.all.crt.pem goto nocert
if not exist ssl\*.key.pem goto nocert
ssh %OPT% %HOST% "umask 077; rm -rf callharu-cert; mkdir callharu-cert"
if errorlevel 1 goto failed
rem The certificate with its chain, and the private key. Only over SSH; removed from the inbox once installed.
scp -q %OPT% ssl\*.all.crt.pem ssl\*.key.pem %HOST%:callharu-cert/
if errorlevel 1 goto failed
:connect
git show HEAD:infra/setup-nginx.sh | ssh %OPT% %HOST% "mkdir -p callharu-dev && cat > callharu-dev/setup-nginx.sh"
if errorlevel 1 goto failed
ssh -t %OPT% %HOST% "bash ~/callharu-dev/setup-nginx.sh dev"
if errorlevel 1 goto failed
echo Callharu development HTTPS configured.
pause
exit /b 0
:nocert
echo Put the certificate (*.all.crt.pem) and its key (*.key.pem) in the ssl folder first.
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
