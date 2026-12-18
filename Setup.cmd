@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3 -c "import sys" >nul 2>&1
if errorlevel 1 goto fallback
py -3 -m venv .venv
if errorlevel 1 goto failed
goto install
:fallback
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -B -c "import stairs; print(stairs.VERSION)"
if errorlevel 1 goto failed
echo Ready. Run Start.cmd to play.
exit /b 0
:failed
echo Setup failed. Check Python 3.12 or 3.13 and your internet connection.
if /i not "%~1"=="--quiet" pause
exit /b 1

