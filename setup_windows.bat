@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title AI Evaluation Pipeline - Windows Setup

echo ============================================================================
echo  AI Evaluation Pipeline - First-Time Windows Setup
echo ============================================================================
echo.

REM Locate Python 3.11+ (prefer py launcher, then python on PATH, then standard local installs)
set "PY_CMD="
set "PY_ARG="

where py >nul 2>nul
if !ERRORLEVEL! EQU 0 (
    for %%V in (3.11 3.12 3.13 3.14) do (
        if not defined PY_CMD (
            py -%%V --version >nul 2>nul
            if !ERRORLEVEL! EQU 0 (
                set "PY_CMD=py"
                set "PY_ARG=-%%V"
            )
        )
    )
)

if not defined PY_CMD (
    where python >nul 2>nul
    if !ERRORLEVEL! EQU 0 (
        python --version >nul 2>nul
        if !ERRORLEVEL! EQU 0 (
            set "PY_CMD=python"
        )
    )
)

if not defined PY_CMD (
    for %%P in (
        "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
    ) do (
        if not defined PY_CMD (
            if exist "%%~P" (
                set "PY_CMD=%%~P"
            )
        )
    )
)

if not defined PY_CMD (
    echo [ERROR] Python 3.11+ was not found.
    echo Please install Python 3.11 from https://www.python.org/downloads/windows/
    echo Check "Add python.exe to PATH" during installation, then re-run this script.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo Using Python: "!PY_CMD!" !PY_ARG!
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment in .venv ...
    "!PY_CMD!" !PY_ARG! -m venv ".venv"
    if !ERRORLEVEL! NEQ 0 (
        echo [ERROR] Failed to create virtual environment.
        if /I not "%~1"=="--no-pause" pause
        exit /b 1
    )
) else (
    echo [1/3] Virtual environment .venv already exists.
)

echo [2/3] Checking/installing lightweight dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if !ERRORLEVEL! NEQ 0 (
    echo [WARNING] Could not upgrade pip; continuing with current pip version.
)
".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] Dependency installation failed.
    if /I not "%~1"=="--no-pause" pause
    exit /b 1
)

echo [3/3] Checking .env configuration ...
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo Created .env from .env.example - edit it later if you add free API keys.
    )
) else (
    echo .env already exists - left untouched.
)

echo.
echo ============================================================================
echo  Setup complete. Run "run_windows.bat" to launch the application.
echo  No API keys? The app launches safely in clearly labelled MOCK mode.
echo ============================================================================
if /I not "%~1"=="--no-pause" pause
exit /b 0
