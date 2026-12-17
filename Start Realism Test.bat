@echo off
title Inferni Discord Translator: realism test
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run "Start Discord Translator.bat" once first, it sets everything up.
  pause
  exit /b 1
)
echo Playing real-looking chats through the bot and your local AI. About two minutes.
.venv\Scripts\python.exe -m tests.realism.run --open %*
pause
