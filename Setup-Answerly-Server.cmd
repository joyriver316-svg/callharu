@echo off
rem Builds and starts the Answerly phone service on the shared server. Sends the last commit:
rem commit your changes first. Run again after the code changes.
cd /d "%~dp0"
set HOST=dplab@1.234.5.214
set OPT=-o StrictHostKeyChecking=yes
git diff --quiet HEAD
if errorlevel 1 echo NOTE: uncommitted changes are not sent. Only the last commit is deployed.
ssh %OPT% %HOST% "umask 077; rm -rf answerly-deploy/src; mkdir -p answerly-deploy/src"
if errorlevel 1 goto failed
git archive --format=tar HEAD | ssh %OPT% %HOST% "tar -xf - -C answerly-deploy/src"
if errorlevel 1 goto failed
ssh -t %OPT% %HOST% "sudo bash ~/answerly-deploy/src/infra/install.sh"
if errorlevel 1 goto failed
echo Answerly phone service is running.
pause
exit /b 0
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
