@echo off
REM =============================================================================
REM S Testing Laboratory — Database Backup
REM Double-click this file. Choose a folder (USB / external drive / network path).
REM Creates a dated .dump file. Older backups in that folder are kept.
REM =============================================================================

setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================================
echo   S Testing Laboratory — Database Backup
echo ============================================================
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

echo [2/2] Opening backup window...
set "PYTHONPATH=%CD%;%PYTHONPATH%"
%PY% scripts\backup_gui.py
if errorlevel 1 (
    echo.
    echo [ERROR] Backup window closed with an error.
    pause
    exit /b 1
)

endlocal
