@echo off
rem Builds and starts the Answerly phone service on 175.126.146.186. Sends the last commit:
rem commit your changes first. Run again after the code changes. No sudo.
cd /d "%~dp0.."
set HOST=knowlearn@175.126.146.186
set OPT=-o StrictHostKeyChecking=yes
git diff --quiet HEAD
if errorlevel 1 echo NOTE: uncommitted changes are not sent. Only the last commit is deployed.
ssh %OPT% %HOST% "umask 077; rm -rf answerly/deploy; mkdir -p answerly/deploy/src"
if errorlevel 1 goto failed
git archive --format=tar HEAD | ssh %OPT% %HOST% "tar -xf - -C answerly/deploy/src"
if errorlevel 1 goto failed
rem The Naver voice keys go from this PC's own key file straight to the server, unseen.
if exist "%USERPROFILE%\.pickin\config.json" python -B infra\naver_keys.py | ssh %OPT% %HOST% "umask 077; cat > answerly/deploy/naver.env"
ssh -t %OPT% %HOST% "bash ~/answerly/deploy/src/infra/install.sh"
if errorlevel 1 goto failed
echo Answerly phone service is running.
pause
exit /b 0
:failed
echo Setup failed. Please check the log above.
pause
exit /b 1
