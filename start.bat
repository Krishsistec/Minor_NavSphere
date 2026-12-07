@echo off
cd /d "%~dp0"
echo ============================================================
echo   Starting SISTec GN NavSphere Campus Server...
echo ============================================================

where python >nul 2>&1
if %errorlevel%==0 (
    start "" http://127.0.0.1:8000
    python app.py
    goto :eof
)

where py >nul 2>&1
if %errorlevel%==0 (
    start "" http://127.0.0.1:8000
    py -3 app.py
    goto :eof
)

echo [ERROR] Python 3 was not found in PATH.
echo Please install Python 3.8+ from https://www.python.org/downloads/
pause
