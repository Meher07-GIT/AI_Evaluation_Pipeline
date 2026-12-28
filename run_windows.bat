@echo off
setlocal
cd /d "%~dp0"
title AI Evaluation Pipeline

if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Running setup_windows.bat first...
    call "%~dp0setup_windows.bat" --no-pause
    if not exist "%~dp0.venv\Scripts\python.exe" exit /b 1
)

echo Starting AI Evaluation Pipeline (Streamlit)...
echo Press Ctrl+C in this window to stop the server.
echo.
"%~dp0.venv\Scripts\python.exe" -m streamlit run "%~dp0app.py"
