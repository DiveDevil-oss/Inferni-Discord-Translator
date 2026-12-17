"""Reply hotkeys for any Discord server, even ones you don't run (like the Italian one).

Type in English in Discord's message box, press Ctrl+Shift+T: the box becomes natural Italian (or whichever
language that server uses). Check it, press Enter. Nothing is ever sent for you.
Ctrl+Shift+L changes the language for the server you're in (remembered per server).
Select someone's message text and press Ctrl+Shift+E to see it in English.

This only presses keys on your own PC, the same as copy and paste. It does not change the Discord app."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path

from . import translate as t

log = logging.getLogger("inferni")

REPLY_KEY = os.getenv("REPLY_HOTKEY", "ctrl+shift+t")
LANG_KEY = os.getenv("LANGUAGE_HOTKEY", "ctrl+shift+l")
READ_KEY = os.getenv("READ_HOTKEY", "ctrl+shift+e")
DEFAULT_LANG = os.getenv("REPLY_LANGUAGE", "Italian")
STYLE = os.getenv("REPLY_STYLE", "casual")


def server_of(title: str) -> str:
    """Discord's window title looks like '#general | Server Name - Discord'. Returns 'Server Name'."""
    title = title.strip()
    for end in (" - Discord", " – Discord"):
        if title.endswith(end):
            title = title[: -len(end)]
    if " | " in title:
        title = title.rsplit(" | ", 1)[1]
    return title.strip() or "Discord"


class Languages:
    """Reply language per server, saved in data/reply-languages.json."""

    def __init__(self, path: Path, default: str = DEFAULT_LANG):
        self.path, self.default = path, default
        self.map: dict[str, str] = json.loads(path.read_text("utf-8")) if path.exists() else {}

    def get(self, server: str) -> str:
        return self.map.get(server, self.default)

    def next(self, server: str) -> str:
        options = t.LANGUAGES
        now = self.get(server)
        lang = options[(options.index(now) + 1) % len(options)] if now in options else options[0]
        self.map[server] = lang
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.map, ensure_ascii=False, indent=1), "utf-8")
        return lang


class Toast:
    """A small note in the bottom-right corner. Tk lives in its own thread; others just send text."""

    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def show(self, text: str, seconds: float = 3.0):
        self.q.put((text, seconds))

    def _run(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg="#0b0b0b")
        label = tk.Label(root, bg="#0b0b0b", fg="#eeeeee", font=("Segoe UI", 11), justify="left",
                         wraplength=420, padx=14, pady=10, highlightthickness=2, highlightbackground="#e8631c")
        label.pack()
        hide = [None]

        def poll():
            try:
                while True:
                    text, seconds = self.q.get_nowait()
                    label.config(text=text)
                    root.update_idletasks()
                    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
                    root.geometry(f"+{root.winfo_screenwidth() - w - 24}+{root.winfo_screenheight() - h - 72}")
                    root.deiconify()
                    if hide[0]:
                        root.after_cancel(hide[0])
                    hide[0] = root.after(int(seconds * 1000), root.withdraw)
            except queue.Empty:
                pass
            root.after(100, poll)

        poll()
        root.mainloop()


def _window_title() -> str:
    if sys.platform != "win32":
        return ""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


class Helper:
    def __init__(self, langs: Languages, toast: Toast):
        self.langs, self.toast = langs, toast
        self.lock = threading.Lock()

    def _copy(self, select_all: bool) -> str:
        import keyboard
        import pyperclip
        keyboard.release("shift")  # the hotkey's own keys would otherwise mix into Ctrl+A / Ctrl+C
        pyperclip.copy("")
        if select_all:
            keyboard.send("ctrl+a")
            time.sleep(0.05)
        keyboard.send("ctrl+c")
        for _ in range(20):
            time.sleep(0.03)
            text = pyperclip.paste()
            if text:
                return text
        return ""

    def reply(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            import keyboard
            import pyperclip
            server = server_of(_window_title())
            lang = self.langs.get(server)
            old = pyperclip.paste()
            text = self._copy(select_all=True).strip()
            if not text:
                self.toast.show("Type your message in English first, then press " + REPLY_KEY.title())
                return
            self.toast.show(f"Writing it in {lang}…", 60)
            r = asyncio.run(t.from_english(text, lang, STYLE))
            if r.get("resting") or not r.get("text"):
                self.toast.show("The local AI isn't answering. Is Ollama running?", 5)
                return
            pyperclip.copy(r["text"])
            keyboard.send("ctrl+a")
            time.sleep(0.05)
            keyboard.send("ctrl+v")
            time.sleep(0.3)
            pyperclip.copy(old)
            self.toast.show(f"{lang} ready. Check it, press Enter to send.\nMeans: {r.get('back') or '?'}", 8)
        except Exception as e:  # never let one bad press stop the hotkeys
            log.exception("Reply hotkey failed")
            self.toast.show(f"Something went wrong: {e}", 5)
        finally:
            self.lock.release()

    def read(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            text = self._copy(select_all=False).strip()
            if not text:
                self.toast.show("Select some message text first (drag over it), then press " + READ_KEY.title())
                return
            self.toast.show("Translating…", 60)
            r = asyncio.run(t.to_english(text))
            if r.get("resting"):
                self.toast.show("The local AI isn't answering. Is Ollama running?", 5)
            elif r["skip"]:
                self.toast.show("That's already English.", 3)
            else:
                self.toast.show(f"{r['language']} → English\n{r['english']}", 12)
        except Exception as e:
            log.exception("Read hotkey failed")
            self.toast.show(f"Something went wrong: {e}", 5)
        finally:
            self.lock.release()

    def language(self):
        server = server_of(_window_title())
        lang = self.langs.next(server)
        self.toast.show(f"Replies in {server}: {lang}", 3)


def start() -> Helper:
    import keyboard
    helper = Helper(Languages(t.ROOT / "data" / "reply-languages.json"), Toast())
    # Work happens in its own thread so the key hook is never held up while the AI thinks.
    go = lambda f: (lambda: threading.Thread(target=f, daemon=True).start())  # noqa: E731
    keyboard.add_hotkey(REPLY_KEY, go(helper.reply), suppress=True)
    keyboard.add_hotkey(READ_KEY, go(helper.read), suppress=True)
    keyboard.add_hotkey(LANG_KEY, go(helper.language), suppress=True)
    log.info("Hotkeys on: %s reply (default %s), %s change language, %s read selected text",
             REPLY_KEY, DEFAULT_LANG, LANG_KEY, READ_KEY)
    return helper
