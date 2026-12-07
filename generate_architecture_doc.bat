@echo off
REM =============================================================================
REM S Testing Laboratory — generate complete architecture Word document
REM Double-click this file, or run from Command Prompt:
REM   generate_architecture_doc.bat
REM   python scripts/write_complete_architecture_docx.py
REM =============================================================================

setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================================
echo   S Testing Laboratory
echo   Complete Architecture Document Generator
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

echo [1/3] Checking Python...
%PY% --version
if errorlevel 1 (
    echo [ERROR] Could not run Python.
    pause
    exit /b 1
)

echo.
echo [2/3] Ensuring dependencies are installed...
%PY% -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo [WARN] pip install reported a problem. Continuing anyway...
)

echo.
echo [3/3] Generating complete architecture document...
echo.

set "PYTHONPATH=%CD%;%PYTHONPATH%"

%PY% scripts\write_complete_architecture_docx.py
set "RC=%ERRORLEVEL%"

echo.
if %RC% neq 0 (
    echo [FAIL] Architecture document generation failed ^(exit code %RC%^).
) else (
    echo [OK] Output: docs\ARCHITECTURE_Complete.docx
)

echo.
pause
exit /b %RC%
endlocal
