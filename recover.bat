@echo off
REM =============================================================================
REM S Testing Laboratory — Database Recovery
REM Double-click this file. Choose a .dump backup file created by backup.bat.
REM Restores into this PC's laboratory database. Then use run_app.bat as usual.
REM =============================================================================

setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================================
echo   S Testing Laboratory — Database Recovery
echo ============================================================
echo.
echo   WARNING: Recovery replaces the current database with the backup.
echo   Close important work in the app before continuing.
echo.

where py >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PY=py -3"
) else (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 (
        set "PY=python"
    ) else (
        echo [ERROR] Python was not found on PATH.
        echo         Install Python 3 and tick "Add Python to PATH", then retry.
        echo.
        pause
        exit /b 1
    )
)

where docker >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker was not found. Start Docker Desktop, then retry.
    echo.
    pause
    exit /b 1
)

echo [1/2] Checking database container...
docker exec sls_lab_db psql -U sls_user -d sls_lab -c "SELECT 1;" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Starting database...
    docker compose up -d
    timeout /t 8 /nobreak >nul
)

echo [2/2] Opening recovery window...
set "PYTHONPATH=%CD%;%PYTHONPATH%"
%PY% scripts\recover_gui.py
if errorlevel 1 (
    echo.
    echo [ERROR] Recovery window closed with an error.
    pause
    exit /b 1
)

endlocal
