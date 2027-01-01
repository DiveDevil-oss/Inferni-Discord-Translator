# Inferni Discord Translator

Version: 1.5.2

Shows non-English Discord messages in English in the normal Discord desktop app, and lets you reply in Italian,
Polish, German... by typing English and pressing a hotkey.
It uses a free local AI (Gemma in Ollama), so messages are translated on your own PC and never go to a cloud service.

It is a Discord **bot** (an official Discord app), not a mod of the Discord app. That keeps your account safe:
changing the Discord client or automating your own account is against Discord's rules and can get you banned.

> Not made by or connected to Discord.

## What you need
- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.11 or newer (tick **Add python.exe to PATH** when installing)
- [Ollama](https://ollama.com/download), then run this once (about an 8 GB download):
  ```powershell
  ollama pull gemma4:12b
  ```
- A graphics card with about 12 GB of memory for quick answers. With less, use a smaller model: set `OLLAMA_MODEL` in `.env`.

Get the code with the green **Code** button on GitHub → **Download ZIP**, and unzip it to a folder you keep.

## Replying in a server where people don't speak English
Works in **any** server or DM, even ones you can't add a bot to:
1. Type your message in Discord's box **in English**.
2. Press **Ctrl+Shift+T**. The box turns into natural Italian, and a small note shows what it means in English.
3. Check it and press **Enter**. Nothing is ever sent for you.

- **Ctrl+Shift+L** changes the reply language for the server you're in (Italian → Polish → German...). Remembered per server.
- **Ctrl+Shift+E** with someone's message text selected (drag over it) shows it in English.
  Or right-click the message → **Apps → Translate to English** (needs step 4, *Add to My Apps*).

This only presses copy and paste keys on your PC, the same as you would. It does not change or automate the Discord app.

The hotkeys work without the bot: if you only want them, skip setup steps 1 to 4, just double-click
**Start Discord Translator.bat**, and when Notepad opens with `.env` save it as it is.

## On top of the normal Discord app (works in every server and DM)
Double-click **Start Discord Overlay.bat** and leave it open. No bot token needed. A **T** appears at the top of Discord.

Desktop shortcuts: double-click **Make desktop shortcuts.bat** once. **Inferni Discord** opens Discord with the translator and
no extra window, **Stop Inferni Discord** switches the translator off. Problems are written to `data\overlay.log`.

- **T** switches it on and off. Off: Discord is exactly as normal.
- Messages in other languages get their English beside them. No room? Then the English covers the message: point at it
  to see the original.
- **Reply: as typed** picks a reply language, remembered per server. Then type English in Discord's own box and press
  Enter: the box turns into that language and a note says what it means. Press Enter again to send it.
  Already wrote it in that language? Then it is sent as it is.
- **Casual / Polite**, **Ideas** (three replies to pick from), **Catch up** (what was said on your screen) and
  **Teach a better way** work like in the WhatsApp translator.

It reads the messages on your screen the way a screen reader does and draws in its own window. Discord's app and files
are not changed, and nothing is sent unless you press Enter.

### On a second PC without its own AI
The overlay can use the AI on another PC of yours. Run Inferni Translator for WhatsApp (0.15.0 or newer) there with
its **Phone access.bat**, and put that address with `/ai` behind it in `.env` on the second PC:
`OLLAMA_URL=https://your-pc.your-tailnet.ts.net:8443/ai`. Only questions to the translator's own model get through.
Taught phrases stay on the PC where you teach them.

## English under every message, automatically (Discord in Chrome)
For servers where you can't add the bot.
1. Double-click **Start Discord Translator.bat** and leave it open.
2. In Chrome open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and pick the
   `extension` folder in here. Do this once.
3. Open https://discord.com/app and sign in. Messages in other languages get their English underneath.

The round **T** button (bottom right) switches it on and off. It turns red if the translator isn't running.
It only reads what's on your screen; it never sends, edits or clicks anything. Reply with Ctrl+Shift+T as above.
(While the translator runs, Ctrl+Shift+T is taken by it, so Chrome's "reopen closed tab" shortcut won't work.)

## Voice chat subtitles
Double-click **Start Voice Subtitles.bat** (after Start Discord Translator.bat has run once). A small window
stays on top and shows what people say in voice chat, in English, a second or two after they say it.
- It listens to your PC's sound output (your headphones), so it works in **any** server,
  with no bot. Pause music and videos, or they get subtitled too.
- The first start downloads the Whisper speech model (about 500 MB for `small`).
- Set `WHISPER_MODEL=medium` for better accuracy if your PC keeps up, or `VOICE_TRANSLATOR=ollama` to have
  the Gemma model do the translating.
- It doesn't know who is speaking; Discord shows that with the green ring.

## Names, slang and your friends' way of saying things
- `data/glossary.txt`: names and words that must never be translated (nicknames, game terms). One per line.
- `data/italian-phrases.md`: `- English => Italian` lines. Replies follow that style,
  and it helps when reading their messages.
  Make `polish-phrases.md`, `german-phrases.md` and so on the same way.
Changes work straight away, no restart needed.

Translations are noted in `data/translations.jsonl` so you can find wrong ones and teach them. It stays on this PC for
14 days at most; delete the file whenever you like.

## What the bot does
- **Automatic (servers where the bot is added):** someone writes in Polish, German, Swedish... and the bot replies
  under it with a small `🇵🇱 Polish → English` card. English messages are ignored, and no one is pinged.
  Obvious English is filtered out before the AI is even asked, so it stays quick.
- **One card per burst:** several quick messages from the same person (within 15 seconds) share one card, which
  grows as they type. If they edit a message the card updates; if they delete it the card follows (or goes).
- **Knows the conversation:** the AI also sees the last few messages, so it knows what "it" or "she" means. They are
  only kept in memory, on your PC.
- **AI off for a moment?** Messages that come in meanwhile are translated when Ollama is back.
- **Flag reactions:** react 🇮🇹 to any message and the bot replies with it in Italian. 🇬🇧 gives English. Works for
  🇵🇱 🇩🇪 🇸🇪 🇳🇱 🇧🇪 🇫🇷 🇷🇴 🇪🇸 🇵🇹 and more. Handy for the people in your server who don't speak English.
- **Right-click → Apps → Translate to English (anywhere):** works on any message, in any server or DM, even where the
  bot isn't a member. Only you see the answer.
- **/say:** type your reply in English, pick a language (and Casual or Polite). It shows how a native speaker would
  write it, plus what it means, only to you. Copy and paste it into the chat.
- **/translator on | off | status:** switch automatic translation per channel (needs Manage Channels).

The automatic part only works in servers where you (or an admin) add the bot. In other servers use right-click.

## Setup (once, about 10 minutes)
1. **Make the bot.** Go to https://discord.com/developers/applications → **New Application**, call it
   *Inferni Translator*.
2. **Token.** Open the **Bot** tab → **Reset Token** → copy it. On the same page turn on
   **Message Content Intent** and save.
3. **Install settings.** Open the **Installation** tab. Tick **User Install** and **Guild Install**.
   Under Default Install Settings: for **Guild Install** add scopes `applications.commands` and `bot`, and
   permissions `Send Messages`, `Send Messages in Threads`, `Read Message History`, `View Channels`.
   For **User Install** add scope `applications.commands`. Save.
4. **Add it.** Copy the **Install Link** from the same tab and open it:
   - *Add to Server* for each server where you want automatic translation (you need Manage Server there).
   - *Add to My Apps* to get right-click translation and /say everywhere.
5. **Start it.** Make sure Ollama is running, then double-click
   **Start Discord Translator.bat**. The first time it sets things up and opens `.env`: paste the token after
   `DISCORD_TOKEN=`, save, close Notepad and double-click it again. Leave the window open.

Slash commands can take a minute to appear the first time. Restart Discord (Ctrl+R) if they don't.

## Settings (`.env`)
| Setting | What it does |
|---|---|
| `DISCORD_TOKEN` | The bot token. Never share it. If it leaks, Reset Token in the portal. |
| `YOUR_NAME` | Optional. Your first name, so replies sound like you. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Your local AI, `gemma4:12b` by default. |
| `REPLY_MODEL` | Model for /say. Empty = `OLLAMA_MODEL`. |
| `REPLY_LANGUAGE` | Language for the reply hotkey in servers you haven't set yet (Italian). |
| `REPLY_STYLE` | `casual` or `polite`. |
| `REPLY_HOTKEY`, `LANGUAGE_HOTKEY`, `READ_HOTKEY` | Change the keys if they clash with something. |
| `READ_MODEL` | Model for reading messages. `translategemma:4b` is faster and made only for translation (`ollama pull translategemma:4b` first). Empty = `OLLAMA_MODEL`. |
| `BURST_WINDOW_SECONDS` | How long quick messages keep sharing one card (15). |
| `WHISPER_MODEL`, `VOICE_TRANSLATOR`, `VOICE_SHOW_ENGLISH` | Voice subtitles, see above. |
| `AUTO_TRANSLATE` | `all` translates in every channel (turn some off with `/translator off`); `chosen` only where you run `/translator on`. |

## Try it without Discord

`Start Realism Test.bat` plays real-looking chats (Italian, Polish, German, Dutch, Japanese and more) through the real
bot code and your local AI, then opens a report. Add your own chats in `tests/realism/chats.json`. The quick tests need
no AI: `.venv\Scripts\python.exe -m pytest`.

## What's safe, and what was left out on purpose
Everything here uses Discord the official way (a bot) or only your own PC (keys, screen, sound). Things that
modify the Discord app (Vencord plugins like lingocord) or automate your own account (self-bots, auto-editing your
sent messages) were left out: Discord can ban accounts for them.

## Tests
The tests also need the voice packages: `.venv\Scripts\python.exe -m pip install -r requirements-voice.txt`

`.venv\Scripts\python.exe -m pytest`

## Licence
MIT, see [LICENSE](LICENSE). Use it, change it and share it.
