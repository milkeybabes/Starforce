@echo off
cd /d "%~dp0"
python -c "import pygame, numpy, PIL" >nul 2>&1
if errorlevel 1 (
    echo Install dependencies once with: python -m pip install -r requirements.txt
    pause
    exit /b 1
)
python starforce.py %*
if errorlevel 1 pause
