@echo off
chcp 65001 >nul
title ATS 2025 Volvo VNL - Auto Dirt & Rain/Snow Telemetry Daemon

REM Locate project root (supports running from github_repo\ or dist\)
set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%src\dirt_daemon.py" (
    set "PROJ_ROOT=%SCRIPT_DIR%"
) else if exist "%SCRIPT_DIR%..\src\dirt_daemon.py" (
    set "PROJ_ROOT=%SCRIPT_DIR%..\"
) else (
    echo [ERROR] Cannot find src\dirt_daemon.py relative to %SCRIPT_DIR%
    pause
    exit /b 1
)

REM Locate Python 3.10+
set "PY_EXE="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    where python >nul 2>nul && set "PY_EXE=python"
)
if "%PY_EXE%"=="" (
    where py >nul 2>nul && set "PY_EXE=py -3"
)
if "%PY_EXE%"=="" (
    echo [ERROR] Python 3 not found. Please install Python 3.10+ first.
    pause
    exit /b 1
)

REM Auto-detect installed folder mod in Documents\American Truck Simulator\mod\
set "ATS_MOD_ROOT=%USERPROFILE%\Documents\American Truck Simulator\mod"
set "STD_MOD=%ATS_MOD_ROOT%\volvo_vnl2025_dirt_mod"
set "WIN_MOD=%ATS_MOD_ROOT%\volvo_vnl2025_dirt_mod_winter"
set "TARGET_MOD="

if exist "%STD_MOD%\manifest.sii" if exist "%WIN_MOD%\manifest.sii" (
    echo ============================================================
    echo   Detected BOTH Standard and Frosty Winter folder mods:
    echo     [1] Standard Edition ^(volvo_vnl2025_dirt_mod^)
    echo     [2] Frosty Winter Edition ^(volvo_vnl2025_dirt_mod_winter^)
    echo ============================================================
    set /p "CHOICE=Select edition to run [1/2, default=1]: "
    if "%CHOICE%"=="2" (
        set "TARGET_MOD=%WIN_MOD%"
    ) else (
        set "TARGET_MOD=%STD_MOD%"
    )
    goto :RUN_DAEMON
)

if exist "%WIN_MOD%\manifest.sii" (
    set "TARGET_MOD=%WIN_MOD%"
    goto :RUN_DAEMON
)
if exist "%STD_MOD%\manifest.sii" (
    set "TARGET_MOD=%STD_MOD%"
    goto :RUN_DAEMON
)

echo [NOTICE] Folder mod not yet copied to:
echo          "%ATS_MOD_ROOT%"
echo          Falling back to local workspace build folder for testing:
set "TARGET_MOD=%PROJ_ROOT%dist\volvo_vnl2025_dirt_mod"

:RUN_DAEMON
echo.
echo [LAUNCH] Starting Telemetry Auto-Daemon for:
echo          "%TARGET_MOD%"
echo.
"%PY_EXE%" "%PROJ_ROOT%src\dirt_daemon.py" --mod-dir "%TARGET_MOD%"
pause
