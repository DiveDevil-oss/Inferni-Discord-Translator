# Changes

## 1.1.0 (2026-12-17): ready to share
- No personal names in the code; your own name is an optional setting (`YOUR_NAME`).
- Installs on Python 3.11 too (the language detection package needed 3.12).
- Italian was listed twice in the reply languages.
- README for new users, MIT licence.

## 2026-12-14: upgrades from other projects
Ideas taken from discord-local-translator, lingocord (ideas only, not its client mod), discord-immersive-translator
and discord-translate:
- Bot: quick messages from one person share one card; cards follow edits and deletes.
- Bot: flag reactions (🇮🇹 → Italian, 🇬🇧 → English, ...).
- `READ_MODEL=translategemma:4b|12b` option, with offline language detection (lingua).
- Voice subtitles from the PC's sound output with Whisper (`Start Voice Subtitles.bat`), any server, no bot.
- Chrome extension for Discord in the browser: English under each message.
- `data/glossary.txt` (never translate) and `data/<language>-phrases.md` (how friends say things).

## 2026-12-14: first version
- Bot with automatic English cards, right-click Translate to English, /say, /translator on|off.
- Hotkeys: Ctrl+Shift+T reply in the server's language, Ctrl+Shift+L change it, Ctrl+Shift+E read selection.
