@echo off
rem Removes Answerly and Pickin from the old server 1.234.5.214 for good. Asks for confirmation there.
cd /d "%~dp0.."
scp -o StrictHostKeyChecking=yes infra/remove-old-server.sh dplab@1.234.5.214:remove-answerly-pickin.sh
if errorlevel 1 goto failed
ssh -t -o StrictHostKeyChecking=yes dplab@1.234.5.214 "sudo bash ~/remove-answerly-pickin.sh; code=$?; rm -f ~/remove-answerly-pickin.sh; exit $code"
if errorlevel 1 goto failed
echo Answerly and Pickin removed from the old server.
pause
exit /b 0
:failed
echo Not completed. Please check the log above.
pause
exit /b 1
