@echo off
setlocal

if /I "%~1"=="/?" goto :usage
if /I "%~1"=="-h" goto :usage
if /I "%~1"=="--help" goto :usage
if "%~1"=="" goto :usage
if "%~2"=="" goto :usage

set "START_DATE=%~1"
set "END_DATE=%~2"
set "PYTHON_EXE=C:\Users\kpyad\Documents\dev\python\python.exe"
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

echo [2/8] Ingesting raw universe files
"%PYTHON_EXE%" scripts\ingest_universe_raw.py --start-month "%START_DATE%" --end-month "%END_DATE%"
if errorlevel 1 goto :fail

echo [3/8] Building processed universe.csv
"%PYTHON_EXE%" scripts\build_universe_csv.py
if errorlevel 1 goto :fail

echo [4/8] Building processed price.csv
"%PYTHON_EXE%" scripts\build_price_csv.py --start-date "%START_DATE%" --end-date "%END_DATE%"
if errorlevel 1 goto :fail

echo [5/8] Seeding fundamentals manifest
"%PYTHON_EXE%" scripts\seed_fundamentals_manifest.py --start-date "%START_DATE%" --end-date "%END_DATE%"
if errorlevel 1 goto :fail

echo [6/8] Discovering and downloading fundamentals raw files
"%PYTHON_EXE%" scripts\ingest_fundamentals_raw.py --discover-missing
if errorlevel 1 goto :fail

echo [7/8] Building processed fundamentals.csv
"%PYTHON_EXE%" scripts\build_fundamentals_csv.py
if errorlevel 1 goto :fail

echo [8/8] Running historical backtest
"%PYTHON_EXE%" scripts\run_mqvlv_index.py --mode backtest --start-date "%START_DATE%" --end-date "%END_DATE%"
if errorlevel 1 goto :fail

echo Historical pipeline completed successfully.
popd >nul
exit /b 0

:usage
echo Usage: %~nx0 YYYY-MM-DD YYYY-MM-DD
echo Example: %~nx0 2018-01-01 2026-03-08
exit /b 1

:fail
set "EXIT_CODE=%ERRORLEVEL%"
echo Historical pipeline failed with exit code %EXIT_CODE%.
popd >nul
exit /b %EXIT_CODE%
