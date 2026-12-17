@echo off
title Inferni Discord Overlay
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First run: setting up Python environment...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
)
.venv\Scripts\python.exe -c "import comtypes, httpx, keyboard, pyperclip, discord, lingua" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m bot.overlay
pause
