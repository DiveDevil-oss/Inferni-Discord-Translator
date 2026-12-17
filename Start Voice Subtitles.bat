@echo off
title Inferni Voice Subtitles
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run Start Discord Translator.bat once first, it sets things up.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -c "import faster_whisper, soundcard" 2>nul || (
  echo First run: installing voice parts, this can take a few minutes...
  .venv\Scripts\python.exe -m pip install -r requirements-voice.txt
)
echo Voice subtitles running. The first start downloads the Whisper model. Close the subtitle window to stop.
.venv\Scripts\python.exe -m bot.voice
pause
