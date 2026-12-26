@echo off
rem Builds and starts the Callharu DEVELOPMENT phone service (callharu-dev-phone) on 175.126.146.186.
rem Sends the last commit: commit your changes first. Run again after the code changes. No sudo.
rem The old service (answerly) is not touched. Production under the new name is set up later.
cd /d "%~dp0.."
set HOST=knowlearn@175.126.146.186
set OPT=-o StrictHostKeyChecking=yes
set DIR=callharu-dev
git diff --quiet HEAD
if errorlevel 1 echo NOTE: uncommitted changes are not sent. Only the last commit is deployed.
ssh %OPT% %HOST% "umask 077; rm -rf %DIR%/deploy; mkdir -p %DIR%/deploy/src"
if errorlevel 1 goto failed
git archive --format=tar HEAD | ssh %OPT% %HOST% "tar -xf - -C %DIR%/deploy/src"
if errorlevel 1 goto failed
ssh -t %OPT% %HOST% "bash ~/%DIR%/deploy/src/infra/install.sh dev"
if errorlevel 1 goto failed
echo Callharu development phone service is running.
pause
exit /b 0
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
