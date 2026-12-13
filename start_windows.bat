@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto ready
py -3 -m venv .venv || goto failed
:ready
if exist .venv\relay-ready goto run
"%PY%" -m pip install -r requirements.txt || goto failed
if /I "%~1"=="edge" goto edge
"%PY%" -m playwright install --only-shell chromium || goto edge
echo ok > .venv\relay-ready
goto run
:edge
echo Proba uzycia Microsoft Edge w oddzielnej sesji.
set "RELAY_EDGE=1"
:run
if /I "%~1"=="edge" set "RELAY_EDGE=1"
echo Relay 1.0 - przegladarka otworzy sie automatycznie.
"%PY%" -m relay.launch || goto failed
exit /b 0
:failed
echo Sprawdz komunikat powyzej i START_PL.md
pause
exit /b 1
