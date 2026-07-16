@echo off
title NiftyTerminal Pro - Install

echo.
echo ====================================
echo     NiftyTerminal Pro Installer
echo ====================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not added to PATH.
    echo Install Python 64-bit first.
    pause
    exit /b
)

echo Python Found.
python --version
echo.

:: Create Virtual Environment
if not exist ".venv" (
    echo Creating Virtual Environment...
    python -m venv .venv
)

call .venv\Scripts\activate

echo.
echo Upgrading pip...
python -m pip install --upgrade pip

if errorlevel 1 (
    echo.
    echo Failed to upgrade pip.
    pause
    exit /b
)

echo.
echo Installing Packages...
python -m pip install ^
aiohttp ^
pandas ^
numpy ^
yfinance ^
cloudscraper

if errorlevel 1 (
    echo.
    echo ====================================
    echo Installation Failed!
    echo ====================================
    pause
    exit /b
)

echo.
echo ====================================
echo Installation Completed Successfully!
echo ====================================
echo.
echo To start the application run:
echo.
echo start.bat
echo.

pause