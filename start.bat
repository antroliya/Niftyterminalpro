@echo off
title NiftyTerminal Pro v3

echo.
echo ====================================
echo      NiftyTerminal Pro v3
echo ====================================
echo.

if not exist ".venv" (
    echo Creating Virtual Environment...
    python -m venv .venv
)

call .venv\Scripts\activate

python -m pip install --upgrade pip

pip install -r requirements.txt

echo.
echo Starting NiftyTerminal Pro...
echo.

python app.py

pause