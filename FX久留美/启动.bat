@echo off
rem ============================================================
rem  FX Kurumi Terminal launcher
rem  Finds a usable Python (with tkinter) and starts fx_terminal.py
rem ============================================================
setlocal
cd /d "%~dp0"

set "APP=fx_terminal.py"
set "PY="

rem --- 1) official py launcher (installed by python.org installer) ----------
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import tkinter" >nul 2>&1
    if not errorlevel 1 set "PY=py -3"
)

rem --- 2) pythonw / python from PATH ---------------------------------------
rem Skip C:\...\WindowsApps\ entries: they are 0-byte Microsoft Store
rem aliases that do nothing (this is the most common "double click does
rem nothing" cause on Windows 10/11).
if not defined PY (
    for %%C in (pythonw.exe python.exe) do (
        if not defined PY (
            for /f "delims=" %%P in ('where %%C 2^>nul') do (
                if not defined PY (
                    for %%Q in ("%%P") do (
                        if %%~zQ GTR 0 (
                            echo %%P | findstr /i /c:"\WindowsApps\" >nul
                            if errorlevel 1 (
                                "%%P" -c "import tkinter" >nul 2>&1
                                if not errorlevel 1 set "PY=%%P"
                            )
                        )
                    )
                )
            )
        )
    )
)

rem --- 3) usual install folders --------------------------------------------
if not defined PY (
    for %%R in (
        "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
        "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
        "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
        "%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe"
        "%ProgramFiles%\Python313\pythonw.exe"
        "%ProgramFiles%\Python312\pythonw.exe"
        "%ProgramFiles%\Python311\pythonw.exe"
        "%ProgramFiles%\Python310\pythonw.exe"
    ) do (
        if not defined PY if exist "%%~R" (
            "%%~R" -c "import tkinter" >nul 2>&1
            if not errorlevel 1 set "PY=%%~R"
        )
    )
)

rem --- 4) optional override: python_path.txt next to this .bat -------------
rem Put the full path of pythonw.exe / python.exe on its first line.
if not defined PY if exist "python_path.txt" (
    for /f "usebackq delims=" %%F in ("python_path.txt") do (
        if not defined PY if exist "%%~fF" set "PY=%%~fF"
    )
)

rem --- 5) give up with instructions ----------------------------------------
if not defined PY (
    echo.
    echo   Python not found.
    echo.
    echo   This program needs Python 3.10+ with tkinter.
    echo   1. Install it from python.org/downloads/windows
    echo      and tick "Add python.exe to PATH" during setup.
    echo   2. Or write the full path of pythonw.exe into python_path.txt
    echo      next to this file.
    echo.
    pause
    exit /b 1
)

start "" %PY% "%APP%"
exit /b 0
