@echo off

REM =============================================================================

REM S Testing Laboratory — run pytest suite

REM Double-click this file, or run from Command Prompt:

REM   run_tests.bat

REM =============================================================================



setlocal EnableExtensions

cd /d "%~dp0"



echo.

echo ============================================================

echo   S Testing Laboratory

echo   Run Test Cases

echo ============================================================

echo.



REM --- Prefer "py" launcher, fall back to "python" ---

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



echo [1/5] Checking Python...

%PY% --version

if errorlevel 1 (

    echo [ERROR] Could not run Python.

    pause

    exit /b 1

)



echo.

echo [2/5] Ensuring dependencies are installed...

%PY% -m pip install -r requirements.txt -q

if errorlevel 1 (

    echo [WARN] pip install reported a problem. Continuing anyway...

)



echo.

echo [3/5] Checking Docker Postgres on port 5433...

set "DB_OK=0"

docker compose ps

docker exec sls_lab_db psql -U sls_user -d sls_lab -c "SELECT 1;" >nul 2>&1

if errorlevel 1 (

    echo [WARN] Database container not ready. Starting it...

    docker compose up -d

    timeout /t 8 /nobreak >nul

    docker exec sls_lab_db psql -U sls_user -d sls_lab -c "SELECT 1;" >nul 2>&1

)

if not errorlevel 1 (

    set "DB_OK=1"

    echo [OK] PostgreSQL is ready for app document preview.

) else (

    echo [ERROR] PostgreSQL not reachable on port 5433.

    echo         App document preview requires Postgres. Start: docker compose up -d

    echo.

    pause

    exit /b 1

)



echo.

set "PYTHONPATH=%CD%;%PYTHONPATH%"

if not exist "tests\reports" mkdir "tests\reports"



echo [4/5] Running unit and integration tests ^(excluding app_preview^)...

echo.

%PY% -m pytest -m "not app_preview" --tb=no -q --junitxml=tests\reports\junit_main.xml

set "RC=%ERRORLEVEL%"



echo.

echo [5/5] App document preview — CTR + protocol + final report ^(food, water, micro^)...

echo        Requires Microsoft Word or LibreOffice for PDF.

echo.

%PY% -m pytest -m app_preview -v --tb=short --junitxml=tests\reports\junit_app.xml

if errorlevel 1 (
    set "RC=1"
    echo.
    echo [WARN] App document preview failed. Food/water/micro CTR+protocol+report
    echo        under tests\output_preview\app_flow\ are written only in step 5.
    echo        See tests\reports\junit_app.xml for details.
    echo        Micro smoke DOCX is still updated in step 4:
    echo        tests\output_preview\app_flow\micro\protocol\Micro_Protocol_smoke_latest.docx
)



echo.

echo Writing Word test report...

%PY% scripts\write_test_run_report_docx.py

if exist "docs\TEST_RUN_LAST.docx" (

    echo Report: docs\TEST_RUN_LAST.docx

)



echo.

if %RC% neq 0 (

    echo [FAIL] Tests failed ^(exit code %RC%^). See docs\TEST_RUN_LAST.docx for passed/failed summary.

) else (

    echo [OK] Tests finished successfully.

    echo.

    echo Canonical app previews ^(Reception - Analyst - Reviewer, dummy data removed from DB^):

    echo   tests\output_preview\app_flow\  — food / water / micro ^(ctr, protocol, final_report^)

    echo.

    echo See docs\TEST_STATUS.md for other optional preview folders.

    if exist "tests\output_preview\app_flow" (

        start "" "%CD%\tests\output_preview\app_flow"

    )

)



echo.

pause

exit /b %RC%

endlocal

