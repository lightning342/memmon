@echo off
echo Installing memmon dependencies...
pip install -r "%~dp0requirements.txt"
if %errorlevel% neq 0 (
    echo.
    echo ERROR: pip install failed. Make sure Python is installed and in your PATH.
    pause
    exit /b 1
)
echo.
echo Done! Run memmon.bat to start, or add it to startup.
pause
