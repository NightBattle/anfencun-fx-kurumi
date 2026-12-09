@echo off
cd /d "%~dp0"

rem find Python from PATH only (no hard-coded local paths)
set "PY=pythonw"
where pythonw >nul 2>&1 || set "PY=python"
where %PY% >nul 2>&1 || (
    echo Python not found. Install Python 3.10+ and tick "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

start "" %PY% "fx_terminal.py"
