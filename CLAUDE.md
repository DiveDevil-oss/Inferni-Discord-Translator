# Inferni Discord Translator

Discord bot that shows non-English messages in English with the local Ollama model. Also reply hotkeys, a Chrome extension for Discord web, and voice subtitles.

- Python: `.venv\Scripts\python.exe`. Run: `Start Discord Translator.bat` (Ollama must be running). Voice: `Start Voice Subtitles.bat` (extra packages in `requirements-voice.txt`).
- Tests: `.venv\Scripts\python.exe -m pytest`. "No module named 'lingua'" means `requirements.txt` is not fully installed.
- Realism test (real AI, about 2 minutes, one message at a time): `.venv\Scripts\python.exe -m tests.realism.run`, chats in `tests/realism/chats.json`. Run it after changing a prompt or `bot/words.py`.
- `bot/context.py`: earlier messages and the flag limit. `bot/words.py`: is it English? `bot/main.py`: the bot. `bot/translate.py`: the Ollama call. `bot/bursts.py`: quick messages share one card. `bot/replies.py`: hotkeys for any server. `bot/overlay.py`: English on top of the desktop app and the Enter key (`Start Discord Overlay.bat`, no token needed). `bot/screen.py`: reads the messages from Discord's window (UI Automation). `bot/detect.py`: offline language detection, for TranslateGemma. `bot/voice.py`: subtitles. `bot/history_log.py`: the translation log, `data/translations.jsonl`. `bot/web.py`: local server for `extension/` (port 8779, this PC only).
- `data/glossary.txt`: words never to translate. `data/<language>-phrases.md`: taught phrases. Don't rewrite them without asking.
- Never change the Discord app or send for the owner: every send is their own Enter press. Test typing on a pretend page, not in real chats.
- Rules: local AI only, nothing leaves this PC. Made to be shared: no real names or tokens in the code, tests or README. The owner decides when the GitHub repo goes public.
- Desktop shortcuts: `make-shortcuts.ps1` makes them, `launch.ps1` starts the overlay hidden and opens Discord, `stop.ps1` stops it. Log: `data/overlay.log`.
- Changelog: `CHANGES.md`. Settings are explained in `.env.example`. Never read: `.env`, `data/translations.jsonl` unless asked to review the log (it holds private chats).
