@echo off
rem Replays the reference calls against the phone service on 175.126.146.186 and brings the
rem result back as a table. Deploy first (Setup-Answerly-Server.cmd): the server must already
rem hold the measuring code. Dials the measuring store's own service code and no other.
rem Run it while no customers are calling: it takes one of the four phone lines.
rem   Measure-Answerly-Server.cmd [suite] [repeats]      default: salon-store 3
cd /d "%~dp0.."
set HOST=knowlearn@175.126.146.186
set OPT=-o StrictHostKeyChecking=yes
set BOX=answerly-answerly-phone-1
set PYTHONUTF8=1
set SUITE=%1
if "%SUITE%"=="" set SUITE=salon-store
set REPEAT=%2
if "%REPEAT%"=="" set REPEAT=3
set BUNDLE=measure\bundles\%SUITE%.bundle.json
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set STAMP=%%t
set RESULT=measure\bundles\%SUITE%.server-%STAMP%
.venv\Scripts\python.exe -m measure.pack measure\suites\%SUITE%.json %BUNDLE%
if errorlevel 1 goto failed
echo Preparing the measuring store on the server...
ssh %OPT% %HOST% "docker exec -i %BOX% python -W ignore -m measure.store add" < %BUNDLE%
if errorlevel 1 goto failed
echo Replaying %SUITE% %REPEAT% time(s). Each call is followed by a wait for the server's own after-call work.
ssh %OPT% %HOST% "docker exec -i %BOX% python -W ignore -m measure.live --repeat %REPEAT%" < %BUNDLE% > %RESULT%.json
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m measure.report %RESULT%.json > %RESULT%.md
echo Result: %RESULT%.md
pause
exit /b 0
:failed
echo Measuring stopped. Nothing else was changed. Please check the lines above.
pause
exit /b 1
