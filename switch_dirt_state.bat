@echo off
chcp 65001 >nul
title ATS 2025 Volvo VNL - Manual Dirt & Snow State Switcher

set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%src\set_dirt_state.py" (
    set "PROJ_ROOT=%SCRIPT_DIR%"
) else if exist "%SCRIPT_DIR%..\src\set_dirt_state.py" (
    set "PROJ_ROOT=%SCRIPT_DIR%..\"
) else (
    echo [ERROR] Cannot find src\set_dirt_state.py
    pause
    exit /b 1
)

set "PY_EXE="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    where python >nul 2>nul && set "PY_EXE=python"
)
if "%PY_EXE%"=="" (
    where py >nul 2>nul && set "PY_EXE=py -3"
)

set "ATS_MOD_ROOT=%USERPROFILE%\Documents\American Truck Simulator\mod"
set "STD_MOD=%ATS_MOD_ROOT%\volvo_vnl2025_dirt_mod"
set "WIN_MOD=%ATS_MOD_ROOT%\volvo_vnl2025_dirt_mod_winter"
set "TARGET_MOD=%PROJ_ROOT%dist\volvo_vnl2025_dirt_mod"

if exist "%STD_MOD%\manifest.sii" set "TARGET_MOD=%STD_MOD%"
if exist "%WIN_MOD%\manifest.sii" if not exist "%STD_MOD%\manifest.sii" set "TARGET_MOD=%WIN_MOD%"
if exist "%STD_MOD%\manifest.sii" if exist "%WIN_MOD%\manifest.sii" (
    echo Detected both editions in ATS mod folder:
    echo   [1] Standard Edition       [2] Frosty Winter Edition
    set /p "ED_CHOICE=Choose target edition [1/2, default=1]: "
    if "%ED_CHOICE%"=="2" set "TARGET_MOD=%WIN_MOD%"
)

:MENU
echo.
echo ============================================================
echo   Target Mod: "%TARGET_MOD%"
echo   Choose Glass + AUTO Body Dirt State:
echo     [0] clean       ^(0%%  Spotless Clean^)
echo     [1] light_30    ^(30%% Light Dust / Winter Salt^)
echo     [2] medium_60   ^(60%% Medium Grime / A-Pillar Snow^)
echo     [3] heavy_100   ^(100%% Heavy Mud / Winter Slush^)
echo     [4] rain_washed ^(Post-Rain Streaks / Snow Wiped^)
echo     [Q] Quit
echo ============================================================
set /p "ST_CHOICE=Enter choice [0/1/2/3/4/Q]: "
if /i "%ST_CHOICE%"=="Q" exit /b 0
set "STATE_ARG=medium_60"
if "%ST_CHOICE%"=="0" set "STATE_ARG=clean"
if "%ST_CHOICE%"=="1" set "STATE_ARG=light_30"
if "%ST_CHOICE%"=="2" set "STATE_ARG=medium_60"
if "%ST_CHOICE%"=="3" set "STATE_ARG=heavy_100"
if "%ST_CHOICE%"=="4" set "STATE_ARG=rain_washed"

"%PY_EXE%" "%PROJ_ROOT%src\set_dirt_state.py" %STATE_ARG% --mod-dir "%TARGET_MOD%"
goto :MENU
