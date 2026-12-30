@echo off
title Discord Badge Studio
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        echo [ERROR] Python 3.10+ not found on PATH.
        pause
        exit /b 1
    )
)

%PY_CMD% -c "import cryptography, dave" >nul 2>nul
if %errorlevel% neq 0 (
    echo [*] Installing required packages from requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
)

echo [*] Launching Discord Badge Studio...
%PY_CMD% main.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Application exited with code %errorlevel%.
    pause
)
