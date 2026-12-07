@echo off
REM =============================================================================
REM S Testing Laboratory — create default admin user (first install only)
REM =============================================================================

setlocal EnableExtensions
cd /d "%~dp0"

where py >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)

if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo Created .env from .env.example.
    )
)

set "PYTHONPATH=%CD%;%PYTHONPATH%"
%PY% scripts/seed_admin.py
if errorlevel 1 (
    echo [ERROR] seed_admin failed.
    pause
    exit /b 1
)
echo.
pause
endlocal
