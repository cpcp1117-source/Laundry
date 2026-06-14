@echo off
echo.
echo ====================================================
echo   Multi-Agent Setup - Installing dependencies
echo ====================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found!
    echo Please download from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during install.
    pause
    exit /b 1
)

echo [OK] Python found:
python --version

echo.
echo Installing required packages...
pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo [ERROR] Package installation failed.
    pause
    exit /b 1
)

echo.
echo ====================================================
echo   Setup complete!
echo.
echo   Next steps:
echo   1. Open .env and fill in your API keys
echo   2. Run pipeline.bat to start the agent
echo ====================================================
echo.
pause
