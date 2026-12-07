@echo off
REM =============================================================================
REM S Testing Laboratory — first-time client install (DB + admin + deps)
REM Double-click once on a new PC, then use run_app.bat daily.
REM =============================================================================

setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================================
echo   S Testing Laboratory — Client setup (first install)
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
        pause
        exit /b 1
    )
)

if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo Created .env from .env.example — edit if needed.
    ) else (
        echo [ERROR] Missing .env.example — cannot create .env
        pause
        exit /b 1
    )
)

echo [1/5] Installing Python dependencies...
%PY% -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo [ERROR] pip install failed.
    pause
    exit /b 1
)

echo [2/5] Starting PostgreSQL (Docker)...
docker compose up -d
timeout /t 8 /nobreak >nul

echo [3/5] Creating database tables and columns...
set "PYTHONPATH=%CD%;%PYTHONPATH%"
%PY% scripts/table_creation.py
if errorlevel 1 (
    echo [ERROR] Table setup failed.
    pause
    exit /b 1
)

echo [4/5] Creating default admin user...
%PY% scripts/seed_admin.py
if errorlevel 1 (
    echo [ERROR] Admin seed failed.
    pause
    exit /b 1
)

echo.
echo [5/5] Setup complete.
echo.
echo   Next: double-click run_app.bat
echo   Browser: http://localhost:8510
echo   Login:   admin + ADMIN_PASSWORD from .env  (change after first login)
echo.
pause
endlocal
