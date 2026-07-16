@echo off
title NiftyTerminal Pro

if not exist ".venv\Scripts\activate.bat" (
    echo Virtual Environment not found.
    echo Run install.bat first.
    pause
    exit /b
)

call .venv\Scripts\activate

echo.
echo Starting NiftyTerminal Pro...
echo.

python app.py

pause