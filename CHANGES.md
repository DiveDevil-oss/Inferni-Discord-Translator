# Changes

## 1.5.2 (2027-01-01)
- A word you have taught it is now used in the translation, instead of sometimes being left as it was.

## 1.5.1 (2026-12-27): quicker
- Each question to the AI starts about a third of a second sooner (measured on one PC): no detour through "localhost",
  and the security setup is made once instead of every time.
- The overlay searches Discord's window twice per look instead of four times, so Discord has less to answer.
- A sleeping model is loaded with the same size as Inferni Translator for WhatsApp uses (32768, or `OLLAMA_NUM_CTX`), so
  the two no longer make each other load it again.

## 1.5.0 (2026-12-22): stays on without getting in the way
- A reply you already wrote in the chat's language is sent as it is, with one Enter. When it isn't sure, it still translates.

## 1.4.0 (2026-12-17): learns for reading too, and keeps a log
- Phrases you teach now also help when reading messages, not only when writing replies.
- Translations are noted in `data/translations.jsonl`, so wrong ones can be found and taught. On this PC only, never in
  git, 14 days at most. Voice subtitles are not noted.

## 1.3.1 (2026-12-17): desktop shortcuts
- `Make desktop shortcuts.bat`: **Inferni Discord** (Discord with the overlay, no extra window) and **Stop Inferni Discord**.

## 1.3.0 (2026-12-17): on top of the normal Discord app
- `Start Discord Overlay.bat`: English beside each message in the desktop app, in every server and DM, without a bot.
- Type English in Discord's box, press Enter to turn it into the chosen language, press Enter again to send.
- Buttons at the top of Discord: on/off, reply language per server, Casual/Polite, Ideas, Catch up, Teach a better way.
- Replies written in the overlay know the last messages of the chat.

## 1.2.0 (2026-12-17): understands the conversation
- The AI sees the last 5 messages (up to 15 minutes back), so "L'ho affondata" is "I sank it", not "I smashed it".
  Bot, flag reactions, right-click and the Chrome extension. Not with TranslateGemma, which takes no context.
- Short foreign messages ("ciao", "komm her", "we zijn in de game") are no longer mistaken for English.
- Messages that arrive while Ollama is off are translated when it is back (the newest 200).
- Flag reactions: at most 5 per person every 30 seconds.
- Shares the AI better with other programs: it uses the size the model is already loaded with, so Ollama doesn't
  reload it each time.
- Chrome extension: "Translating..." no longer stays under messages that turn out to be English.
- `Start Realism Test.bat`: plays real-looking chats through the bot and your local AI, and shows a report.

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
