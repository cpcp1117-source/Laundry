@echo off
echo.
echo ====================================================
echo   Pushing tasks to Linear...
echo ====================================================
echo.
cd /d "%~dp0"
python create_issues.py
echo.
pause
