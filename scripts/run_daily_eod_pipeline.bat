@echo off
setlocal

if /I "%~1"=="/?" goto :usage
if /I "%~1"=="-h" goto :usage
if /I "%~1"=="--help" goto :usage

set "RUN_DATE=%~1"
if "%RUN_DATE%"=="" (
    for /f %%I in ('powershell -NoProfile -Command "(Get-Date).ToString('yyyy-MM-dd')"') do set "RUN_DATE=%%I"
)
set "PYTHON_EXE=C:\Users\kpyad\Documents\dev\python\python.exe"

set "FUNDAMENTALS_START_DATE="
if "%~2"=="" (
    for /f %%I in ('powershell -NoProfile -Command "(Get-Date '%RUN_DATE%').AddYears(-1).ToString('yyyy-MM-dd')"') do set "FUNDAMENTALS_START_DATE=%%I"
) else (
    set "FUNDAMENTALS_START_DATE=%~2"
)

for /f %%I in ('powershell -NoProfile -Command "(Get-Date '%RUN_DATE%').ToString('yyyy-MM-01')"') do set "RUN_MONTH=%%I"

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."
pushd "%PROJECT_ROOT%" >nul || exit /b 1

if not exist "%PYTHON_EXE%" (
    echo Python executable not found at %PYTHON_EXE%.
    popd >nul
    exit /b 1
)

echo [1/8] Initializing data layout
"%PYTHON_EXE%" scripts\init_data_layout.py
if errorlevel 1 goto :fail

echo [2/8] Refreshing current-month raw universe files
"%PYTHON_EXE%" scripts\ingest_universe_raw.py --start-month "%RUN_MONTH%" --end-month "%RUN_MONTH%"
if errorlevel 1 goto :fail

echo [3/8] Building processed universe.csv
"%PYTHON_EXE%" scripts\build_universe_csv.py
if errorlevel 1 goto :fail

echo [4/8] Refreshing processed price.csv through %RUN_DATE%
"%PYTHON_EXE%" scripts\build_price_csv.py --start-date "%RUN_DATE%" --end-date "%RUN_DATE%"
if errorlevel 1 goto :fail

echo [5/8] Seeding recent fundamentals manifest
"%PYTHON_EXE%" scripts\seed_fundamentals_manifest.py --start-date "%FUNDAMENTALS_START_DATE%" --end-date "%RUN_DATE%"
if errorlevel 1 goto :fail

echo [6/8] Discovering and downloading fundamentals raw files
"%PYTHON_EXE%" scripts\ingest_fundamentals_raw.py --discover-missing
if errorlevel 1 goto :fail

echo [7/8] Building processed fundamentals.csv
"%PYTHON_EXE%" scripts\build_fundamentals_csv.py
if errorlevel 1 goto :fail

echo [8/8] Running daily index refresh
"%PYTHON_EXE%" scripts\run_mqvlv_index.py --mode daily --end-date "%RUN_DATE%"
if errorlevel 1 goto :fail

echo Daily EOD pipeline completed successfully for %RUN_DATE%.
popd >nul
exit /b 0

:usage
echo Usage: %~nx0 [RUN_DATE] [FUNDAMENTALS_START_DATE]
echo Example: %~nx0 2026-03-08 2025-03-08
echo If RUN_DATE is omitted, today's local date is used.
echo If FUNDAMENTALS_START_DATE is omitted, the script uses RUN_DATE minus 1 year.
exit /b 1

:fail
set "EXIT_CODE=%ERRORLEVEL%"
echo Daily EOD pipeline failed with exit code %EXIT_CODE%.
popd >nul
exit /b %EXIT_CODE%
