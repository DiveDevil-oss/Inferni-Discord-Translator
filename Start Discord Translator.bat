@echo off
title Inferni Discord Translator
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First run: setting up Python environment...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
if not exist .env (
  copy .env.example .env >nul
  echo Opening .env: paste your bot token after DISCORD_TOKEN=, save, then run this again.
  notepad .env
  exit /b
)
echo Inferni Discord Translator running. Close this window to stop.
.venv\Scripts\python.exe -m bot.main
pause
