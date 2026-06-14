@echo off
setlocal

set AGENT_DIR=%~dp0
set WAIT_SECONDS=180

echo.
echo ====================================================
echo   Multi-Agent Pipeline Started
echo   Dir: %AGENT_DIR%
echo   Cycle: create -> fetch -> wait -> post
echo   Press Ctrl+C to stop
echo ====================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please run setup.bat first.
    pause
    exit /b 1
)

:LOOP
echo [%time%] -- New cycle starting --

:: Step 0: Check for pending tasks from Cowork and push to Linear
if exist "%AGENT_DIR%pending_tasks.json" (
    echo [%time%] Step 0: New tasks from Cowork detected, pushing to Linear...
    cd /d "%AGENT_DIR%"
    python create_issues.py
    echo.
) else (
    echo [%time%] Step 0: No pending tasks from Cowork.
)

:: Step 1: Fetch Todo issues from Linear into inbox/
echo [%time%] Step 1: Fetching Linear tasks...
cd /d "%AGENT_DIR%"
python fetch_tasks.py
echo.

:: Step 2: Wait for Cowork AI to process inbox/
echo [%time%] Step 2: Waiting %WAIT_SECONDS% sec for Cowork AI...
timeout /t %WAIT_SECONDS% /nobreak >nul
echo.

:: Step 3: Post results from outbox/ back to Linear
echo [%time%] Step 3: Posting results to Linear...
python post_result.py --all
echo.

echo [%time%] -- Cycle done. Next in 2 min --
echo.
timeout /t 120 /nobreak >nul
goto LOOP
