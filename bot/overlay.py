"""The translator on top of the normal Discord app, working like the WhatsApp one.

T on:  English appears beside each message in another language. Where there is no room beside it, the English
       covers the message; point at it to see the original.
       With a reply language chosen, type English in Discord's own box and press Enter: the box turns into that
       language. Read what it means, press Enter again and Discord sends it.
T off: Discord is exactly as normal.

Discord is never changed. The messages are read from the screen the way a screen reader does (bot/screen.py), the
English is drawn in Inferni's own window on top, and nothing is sent unless you press Enter yourself.
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import logging
import queue
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from pathlib import Path

from . import glossary
from . import translate as t
from .context import MESSAGES, line
from .replies import server_of
from .screen import EDIT, Box, Reader, Screen, find_discord, title_of, user32
from .words import already_in, worth_checking

log = logging.getLogger("inferni")
CLEAR = "#010203"     # this colour is see-through in the overlay window
BACK, EDGE, INK, HOVER = "#1e1f22", "#f26b21", "#f2f3f5", "#35373c"
PAUSE = 0.3           # a rest for the graphics card between two AI jobs; never two at once
ENTER_ID, WM_HOTKEY = 1, 0x0312


# ---------------------------------------------------------------------------- small rules, easy to test
def place(words: Box, row_right: int, width: int, lines, line_h: int) -> tuple[str, Box]:
    """Where the English goes. 'beside' when it fits next to the message without getting taller than it,
    otherwise 'cover' (over the message). lines(w) says how many lines the English needs in w pixels."""
    left, top, right, bottom = words
    room = row_right - right - 34
    if room >= min(width, 220):
        w = min(width, room)
        if lines(w) * line_h <= (bottom - top) + 8:
            return "beside", (right + 14, top, right + 14 + w, top + lines(w) * line_h)
    w = max(min(max(width, right - left), row_right - left - 24), 120)
    return "cover", (left, top, left + w, max(bottom, top + lines(w) * line_h))


def bare(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def already(typed: str, ready: str) -> bool:
    """Is the box still our translation, perhaps with a word or two changed by hand?"""
    if not ready:
        return False
    if bare(typed) == bare(ready):
        return True
    a, b = set(re.findall(r"\w+", typed.lower())), set(re.findall(r"\w+", ready.lower()))
    return bool(a) and len(a & b) >= 0.6 * max(len(a), len(b))


def leave_alone(typed: str) -> bool:
    """Nothing to translate: empty, a /command, or only emoji, links and mentions."""
    if not typed or typed.startswith("/"):
        return True
    rest = re.sub(r"https?://\S+|<[@#:a][^>]*>|[@#]\S+|:\w+:", "", typed)
    return not re.search(r"[^\W\d_]", rest)


class Settings:
    def __init__(self, path: Path):
        self.path, self.on, self.style, self.langs = path, True, "casual", {}
        try:
            d = json.loads(path.read_text("utf-8"))
            self.on = bool(d.get("on", True))
            self.style = "polite" if d.get("style") == "polite" else "casual"
            self.langs = {str(k): v for k, v in d.get("langs", {}).items() if v in t.LANGUAGES}
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps({"on": self.on, "style": self.style, "langs": self.langs},
                                        ensure_ascii=False, indent=1), "utf-8")


# ---------------------------------------------------------------------------- everything the threads share
class Shared:
    def __init__(self, settings: Settings):
        self.set = settings
        self.hwnd: int | None = None
        self.screen = Screen()
        self.version = 0                          # goes up when there is something new to draw
        self.done: dict[tuple, dict | str] = {}   # (message id, text) -> translation or "skip"
        self.wanted: list[tuple] = []             # visible messages still to translate, newest first
        self.offline = False
        self.busy = False                         # a reply is being written
        self.ready = ""                           # our translation that is in the box now
        self.urgent: queue.Queue = queue.Queue()  # things you asked for go before messages
        self.paste: queue.Queue = queue.Queue()
        self.ui: queue.Queue = queue.Queue()
        self.stop = threading.Event()

    @property
    def server(self) -> str:
        return server_of(self.screen.title)

    @property
    def lang(self) -> str | None:
        return self.set.langs.get(self.server)

    def say(self, text: str, seconds: float = 6, **more):
        self.ui.put({"text": text, "seconds": seconds, **more})

    def chat(self, limit: int = MESSAGES) -> list[str]:
        return [line(m.author, m.text) for m in self.screen.messages if m.text][-limit:]


def foreground() -> int:
    return user32.GetForegroundWindow() or 0


# ---------------------------------------------------------------------------- thread 1: what is on screen
def watch(s: Shared):
    reader, last, changed = Reader(), None, 0.0
    while not s.stop.is_set():
        try:
            if not s.hwnd or not user32.IsWindow(wintypes.HWND(s.hwnd)):
                s.hwnd = find_discord()
            if not s.hwnd or user32.IsIconic(wintypes.HWND(s.hwnd)):
                s.stop.wait(1)
                continue
            if not s.set.on:
                r = wintypes.RECT()
                user32.GetWindowRect(wintypes.HWND(s.hwnd), ctypes.byref(r))
                s.screen = Screen(title=title_of(s.hwnd), window=(r.left, r.top, r.right, r.bottom))
                s.wanted, last = [], None
                s.version += 1
                s.stop.wait(0.3)
                continue
            now = reader.look(s.hwnd)
            wanted = []
            for m in now.messages:
                key = (m.id, m.text)
                if key in s.done:
                    continue
                if not worth_checking(m.text):
                    s.done[key] = "skip"
                elif m.box[3] > m.view[1] and m.box[1] < m.view[3]:
                    before = [line(x.author, x.text) for x in now.messages if x.text and int(x.id) < int(m.id)]
                    wanted.insert(0, (key, before[-MESSAGES:]))
            s.screen, s.wanted = now, wanted
            look = (now.window, [(m.id, m.text, m.box) for m in now.messages], now.composer)
            if look != last:
                last, changed = look, time.monotonic()
                s.version += 1
            if len(s.done) > 5000:
                s.done.clear()
            # Quick while the chat moves, gentle when it is still or Discord is in the background.
            s.stop.wait(0.03 if time.monotonic() - changed < 1.5 else 0.25 if foreground() == s.hwnd else 0.6)
        except Exception as e:  # Discord redraws while we read: look again
            log.debug("Could not read Discord: %s", e)
            s.stop.wait(0.4)


# ---------------------------------------------------------------------------- thread 2: the AI, one job at a time
async def ai_loop(s: Shared):
    retry_at = 0.0
    while not s.stop.is_set():
        try:
            job = s.urgent.get_nowait()
        except queue.Empty:
            job = None
        wanted = s.wanted
        if job:
            try:
                await job()
            except Exception:
                log.exception("An AI job failed")
                s.say("Something went wrong. Try again.")
        elif wanted and time.monotonic() >= retry_at:
            key, context = wanted[0]
            try:
                r = await t.to_english(key[1], context)
            except Exception:
                log.exception("A message could not be translated")
                r = {"skip": True, "english": None}
            if r.get("resting"):
                s.offline, retry_at = True, time.monotonic() + 15
            else:
                s.offline = False
                s.done[key] = "skip" if r["skip"] or not r["english"] else {"language": r["language"],
                                                                           "english": r["english"]}
                s.wanted = [w for w in s.wanted if w[0] != key]
            s.version += 1
        else:
            await asyncio.sleep(0.1)
            continue
        await asyncio.sleep(PAUSE)


# ---------------------------------------------------------------------------- thread 3: Enter in Discord's box
def press_enter():
    user32.keybd_event(0x0D, 0x1C, 0, 0)
    user32.keybd_event(0x0D, 0x1C, 2, 0)


class Keys:
    """Enter is only taken while Discord is in front and a reply language is chosen. Windows gives it back by itself
    the moment this program stops."""

    def __init__(self, s: Shared):
        self.s, self.held = s, False

    def hold(self, want: bool):
        if want and not self.held:
            self.held = bool(user32.RegisterHotKey(None, ENTER_ID, 0x4000, 0x0D))
        elif self.held and not want:
            user32.UnregisterHotKey(None, ENTER_ID)
            self.held = False

    def pass_on(self):
        self.hold(False)
        press_enter()
        time.sleep(0.03)

    def typed(self, r: Reader) -> str | None:
        """The text in the message box, or None when the cursor is somewhere else (search, editing a message)."""
        e, box = r.uia.GetFocusedElement(), self.s.screen.composer
        if not e or not box or e.CurrentControlType != EDIT:
            return None
        b = e.CurrentBoundingRectangle
        if abs(b.left - box[0]) > 6 or abs(b.bottom - box[3]) > 12:
            return None
        r.composer = e
        return r.box_text()

    def enter(self, r: Reader):
        s = self.s
        if foreground() != s.hwnd:
            return self.pass_on()
        text = self.typed(r)
        if text and already(text, s.ready):
            s.ready = ""
            s.ui.put({"close": True})
            return self.pass_on()
        if text is None or leave_alone(text) or already_in(text, s.lang) or r.picking(s.hwnd):
            return self.pass_on()
        if s.busy:
            return s.say("Still writing it…", 60)
        s.busy = True
        lang, style, channel, context = s.lang, s.set.style, s.screen.channel, s.chat()
        s.say(f"Writing it in {lang}…", 120)

        async def job():
            try:
                a = await t.from_english(text, lang, style, context)
            except Exception:
                log.exception("Reply failed")
                a = {"resting": True}
            if a.get("resting") or not a.get("text"):
                s.busy = False
                return s.say("The local AI isn't answering. Is Ollama running? Your message is still in the box.", 10)
            s.paste.put({"was": text, "text": a["text"], "back": a.get("back"), "lang": lang, "channel": channel})
        s.urgent.put(job)

    def put(self, r: Reader, p: dict):
        """Swap the box for the translation, only if you are still there and did not change anything."""
        import keyboard
        import pyperclip
        s = self.s
        idea = "was" not in p
        if not idea:
            s.busy = False
        note = f"{p['lang']}: {p['text']}"
        if foreground() != s.hwnd or s.screen.channel != p["channel"]:
            return s.say("You moved to another chat, so I left the box alone.\n" + note, 12)
        if idea:  # you clicked an idea, so the cursor may not be in the box yet
            r.look(s.hwnd)
            if r.composer:
                r.composer.SetFocus()
                time.sleep(0.1)
        now = self.typed(r)
        if now is None:
            return s.say("Click in the message box and try again.\n" + note, 12)
        if idea and now and not already(now, s.ready):
            return s.say("There is already something in the box, so I left it.\n" + note, 12)
        if not idea and now != p["was"]:
            return s.say("You changed the message, so I left it. Press Enter when it is ready.", 8)
        try:
            old = pyperclip.paste()
        except Exception:
            old = ""
        pyperclip.copy(p["text"])
        keyboard.send("ctrl+a")
        time.sleep(0.05)
        keyboard.send("ctrl+v")
        for _ in range(20):
            time.sleep(0.05)
            now = self.typed(r) or ""
            if bare(now) == bare(p["text"]):
                break
        pyperclip.copy(old)
        if bare(now) != bare(p["text"]):
            return s.say("Discord did not take the text. Here it is:\n" + note, 15)
        s.ready = p["text"]
        s.say(f"Means: {p['back'] or '?'}\nPress Enter to send it.", 45, teach=(p.get("was") or p["back"], p["lang"]))

    def run(self):
        r, msg, s = Reader(), wintypes.MSG(), self.s
        while not s.stop.is_set():
            self.hold(bool(s.set.on and s.lang and s.hwnd and s.screen.composer and foreground() == s.hwnd))
            user32.MsgWaitForMultipleObjects(0, None, False, 50, 0x04FF)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == WM_HOTKEY and msg.wParam == ENTER_ID:
                    try:
                        self.enter(r)
                    except Exception:
                        log.exception("Enter failed")
                        s.busy = False
                        s.say("I could not read the box, so nothing was sent. Press Enter again, or click T to turn "
                              "me off.", 8)
            try:
                p = s.paste.get_nowait()
            except queue.Empty:
                continue
            try:
                self.put(r, p)
            except Exception:
                log.exception("Paste failed")
                s.say("I could not put the text in the box. Here it is:\n" + p["text"], 15)
        self.hold(False)


# ---------------------------------------------------------------------------- the windows you see
def style_window(win: tk.Toplevel, through: bool) -> int:
    """Never takes the cursor away from Discord and stays off the taskbar. through: clicks go to Discord."""
    win.update_idletasks()
    hwnd = user32.GetAncestor(wintypes.HWND(win.winfo_id()), 2)
    get, put = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW
    get.restype = ctypes.c_ssize_t
    put.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    put(hwnd, -20, get(wintypes.HWND(hwnd), -20) | 0x08000000 | 0x80 | (0x80000 | 0x20 if through else 0))
    return hwnd


class View:
    def __init__(self, s: Shared):
        self.s, self.drawn, self.covers = s, -1, []
        self.root = tk.Tk()
        self.root.withdraw()
        self.layer = self._window()
        self.layer.attributes("-transparentcolor", CLEAR)
        self.canvas = tk.Canvas(self.layer, bg=CLEAR, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.dock, self.card = self._window(), self._window()
        self.dock.configure(bg=BACK)
        self.card.configure(bg=EDGE)
        self.handles = {w: style_window(w, w is self.layer) for w in (self.layer, self.dock, self.card)}
        self.where: dict[tk.Toplevel, Box | None] = {}
        self.font, self.small = tkfont.Font(family="Segoe UI", size=-15), tkfont.Font(family="Segoe UI", size=-12)
        self.scale, self.card_until, self.dock_look = 1.0, 0.0, None
        self.root.after(50, self.tick)

    def _window(self) -> tk.Toplevel:
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.withdraw()
        return w

    # ---- placing windows
    def put(self, w: tk.Toplevel, box: Box | None):
        if box != self.where.get(w):
            self.where[w] = box
            if box is None:
                w.withdraw()
            else:
                w.geometry(f"{box[2] - box[0]}x{box[3] - box[1]}+{box[0]}+{box[1]}")
                w.deiconify()

    def above_discord(self):
        """Just above Discord, not above everything: a window in front of Discord also covers the English."""
        ours = {self.handles[w] for w, b in self.where.items() if b}
        up = lambda h: user32.GetWindow(wintypes.HWND(h), 3)  # noqa: E731
        left, h = set(ours), up(self.s.hwnd)
        while h in left:
            left.discard(h)
            h = up(h)
        for w in left:
            over = up(self.s.hwnd)
            while over in ours:
                over = up(over)
            user32.SetWindowPos(wintypes.HWND(w), wintypes.HWND(over or 0), 0, 0, 0, 0, 0x0013)

    # ---- the English beside the messages
    def lines(self, text: str, width: int) -> int:
        n = 0
        for part in text.split("\n"):
            n, used = n + 1, 0
            for word in re.findall(r"\S+\s*", part):
                if used and used + self.font.measure(word.rstrip()) > width:
                    n, used = n + 1, 0
                w = self.font.measure(word)
                n, used = n + w // max(width, 1), used + w
        return n

    def draw(self):
        s, c = self.s, self.canvas
        c.delete("all")
        self.covers = []
        win, pad, line_h = s.screen.window, round(8 * self.scale), self.font.metrics("linespace")
        for i, m in enumerate(s.screen.messages):
            r = s.done.get((m.id, m.text))
            if not isinstance(r, dict) or m.box[1] < m.view[1] - 4 or m.box[1] > m.view[3] - line_h:
                continue
            text = r["english"]
            width = max(self.font.measure(p) for p in text.split("\n")) + 2 * pad + 6
            how, (left, top, right, bottom) = place(
                m.box, m.row_right, width, lambda w: self.lines(text, w - 2 * pad - 4), line_h)  # noqa: B023
            x, y, x2, y2 = left - win[0], top - win[1], right - win[0], min(bottom, m.view[3]) - win[1]
            tag, edge = f"m{i}", x - 4 if how == "cover" else x
            c.create_rectangle(edge, y - 1, x2, y2 + 1, fill=BACK, outline="", tags=tag)
            c.create_rectangle(edge, y - 1, edge + 3, y2 + 1, fill=EDGE, outline="", tags=tag)
            c.create_text(x + pad, y, text=text, anchor="nw", width=x2 - x - 2 * pad, font=self.font, fill=INK, tags=tag)
            if how == "cover":
                self.covers.append((tag, (left, top, right, bottom)))

    def peek(self):
        """Point at English that covers a message to see the original."""
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        for tag, (left, top, right, bottom) in self.covers:
            over = left <= p.x <= right and top <= p.y <= bottom
            self.canvas.itemconfigure(tag, state="hidden" if over else "normal")

    # ---- the buttons
    def button(self, parent, text, do, main=False, **kw):
        b = tk.Label(parent, text=text, font=self.small, bg=EDGE if main else BACK, fg="#ffffff" if main else INK,
                     padx=round(8 * self.scale), pady=round(3 * self.scale), cursor="hand2", **kw)
        b.bind("<Button-1>", lambda _e: do())
        if not main:
            b.bind("<Enter>", lambda _e: b.configure(bg=HOVER))
            b.bind("<Leave>", lambda _e: b.configure(bg=BACK))
        return b

    def draw_dock(self):
        s = self.s
        look = (s.set.on, s.offline, s.lang, s.set.style, self.scale)
        if look != self.dock_look:
            self.dock_look = look
            for w in self.dock.winfo_children():
                w.destroy()
            parts = [self.button(self.dock, "T", self.toggle, main=s.set.on)]
            if s.set.on:
                parts.append(self.button(self.dock, f"Reply: {s.lang or 'as typed'}", self.pick_language))
                if s.lang:
                    parts.append(self.button(self.dock, s.set.style.title(), self.change_style))
                    parts.append(self.button(self.dock, "Ideas", self.ideas))
                parts.append(self.button(self.dock, "Catch up", self.catch_up))
                if s.offline:
                    parts.append(tk.Label(self.dock, text="AI off", font=self.small, bg=BACK, fg=EDGE, padx=8))
            for p in parts:
                p.pack(side="left")
            self.dock.update_idletasks()
        w, h = self.dock.winfo_reqwidth(), self.dock.winfo_reqheight()
        _, top, right, _ = s.screen.window
        edge = 8 if user32.IsZoomed(wintypes.HWND(s.hwnd)) else 0  # a maximised window hangs over the screen edge
        right -= edge + round(210 * self.scale)
        self.put(self.dock, (right - w, top + edge + 2, right, top + edge + 2 + h))

    def toggle(self):
        self.s.set.on = not self.s.set.on
        self.s.set.save()
        self.s.version += 1
        self.close()

    def change_style(self):
        self.s.set.style = "casual" if self.s.set.style == "polite" else "polite"
        self.s.set.save()

    def pick_language(self):
        server = self.s.server

        def choose(lang):
            self.s.set.langs.pop(server, None)
            if lang:
                self.s.set.langs[server] = lang
            self.s.set.save()
            self.show(f"Replies in {server}: {lang}. Type English and press Enter." if lang
                      else f"Replies in {server} go out as you type them.", 5)
        self.show(f"Reply language for {server}", 60,
                  [("As typed", lambda: choose(None))] + [(x, lambda x=x: choose(x)) for x in t.LANGUAGES])

    def ideas(self):
        s = self.s
        lang, style, context, channel = s.lang, s.set.style, s.chat(12), s.screen.channel
        if not context:
            return self.show("There are no messages to answer here.", 5)
        self.show("Thinking of three replies…", 120)

        async def job():
            s.ui.put({"ideas": await t.suggest(context, lang, style), "lang": lang, "channel": channel, "seconds": 90})
        s.urgent.put(job)

    def catch_up(self):
        s, context = self.s, self.s.chat(40)
        if not context:
            return self.show("There are no messages here.", 5)
        self.show("Reading the chat…", 120)

        async def job():
            s.say(await t.summary(context) or "The local AI isn't answering. Is Ollama running?", 120)
        s.urgent.put(job)

    # ---- the card above the message box
    def close(self):
        self.card_until = 0.0
        self.put(self.card, None)

    def show(self, text: str, seconds: float = 6, buttons=(), stacked: bool = False):
        for w in self.card.winfo_children():
            w.destroy()
        box = tk.Frame(self.card, bg=BACK, padx=12, pady=8)
        box.pack(padx=(3, 0), fill="both", expand=True)
        wide = round(440 * self.scale)
        top = tk.Frame(box, bg=BACK)
        top.pack(fill="x")
        self.button(top, "✕", self.close).pack(side="right", anchor="n")
        tk.Label(top, text=text, font=self.font, bg=BACK, fg=INK, justify="left", anchor="w",
                 wraplength=wide - round(50 * self.scale)).pack(side="left", fill="x", expand=True)
        row, used = None, wide
        for name, do in buttons:
            if stacked:
                self.button(box, name, do, wraplength=wide - 20, justify="left", anchor="w").pack(fill="x", pady=2)
                continue
            w = self.small.measure(name) + round(18 * self.scale)
            if row is None or used + w > wide:
                row, used = tk.Frame(box, bg=BACK), 0
                row.pack(fill="x")
            self.button(row, name, do).pack(side="left")
            used += w
        self.card.update_idletasks()
        self.card_until = time.monotonic() + seconds
        self.place_card()

    def place_card(self):
        s = self.s
        w, h = self.card.winfo_reqwidth(), self.card.winfo_reqheight()
        left, top, right, bottom = s.screen.window
        c = s.screen.composer or (left, bottom - 80, right - 20, bottom - 20)
        x, y = max(left + 8, c[2] - w), max(top + 40, c[1] - h - 14)
        self.put(self.card, (x, y, x + w, y + h))

    def teach(self, en: str, lang: str):
        self.close()
        w = tk.Toplevel(self.root, bg=BACK, padx=14, pady=12)
        w.title("Teach the translator")
        w.attributes("-topmost", True)
        tk.Label(w, text=f"How would they really say this in {lang}?\n{en}", bg=BACK, fg=INK, font=self.font,
                 justify="left", wraplength=420).pack(anchor="w")
        e = tk.Entry(w, width=52, font=self.font)
        e.pack(fill="x", pady=8)

        def save(_e=None):
            try:
                glossary.teach(en, e.get(), lang)
            except ValueError:
                return
            w.destroy()
            self.show("Learned. I'll use it from now on.", 5)
        e.bind("<Return>", save)
        self.button(w, "Remember this", save, main=True).pack(anchor="e")
        w.geometry(f"+{self.s.screen.window[0] + 200}+{self.s.screen.window[1] + 200}")
        e.focus_force()

    def messages(self):
        while True:
            try:
                m = self.s.ui.get_nowait()
            except queue.Empty:
                return
            if m.get("close"):
                self.close()
            elif "ideas" in m:
                use = lambda i, m=m: self.s.paste.put(  # noqa: E731
                    {"text": i["text"], "back": i["en"], "lang": m["lang"], "channel": m["channel"]})
                self.show("Pick one to put it in the box." if m["ideas"] else "The local AI gave no ideas. Try again.",
                          m["seconds"], [(f"{i['en']}\n{i['text']}", lambda i=i: use(i)) for i in m["ideas"]], True)
            else:
                extra = [("Teach a better way", lambda m=m: self.teach(*m["teach"]))] if m.get("teach") else []
                self.show(m["text"], m["seconds"], extra)

    def tick(self):
        s = self.s
        if s.stop.is_set():
            return self.root.destroy()
        try:
            self.messages()
            if not s.hwnd or not user32.IsWindow(wintypes.HWND(s.hwnd)) or user32.IsIconic(wintypes.HWND(s.hwnd)) \
                    or s.screen.window[2] <= s.screen.window[0]:
                for w in self.handles:
                    self.put(w, None)
            else:
                scale = (user32.GetDpiForWindow(wintypes.HWND(s.hwnd)) or 96) / 96
                if scale != self.scale:
                    self.scale, self.drawn = scale, -1
                    self.font.configure(size=-round(15 * scale))
                    self.small.configure(size=-round(12 * scale))
                self.put(self.layer, s.screen.window if s.set.on else None)
                if self.drawn != s.version:
                    self.drawn = s.version
                    self.draw()
                self.peek()
                self.draw_dock()
                if self.card_until > time.monotonic():
                    self.place_card()
                else:
                    self.put(self.card, None)
                self.above_discord()
        except Exception:
            log.exception("Drawing failed")
        self.root.after(40, self.tick)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for name in ("httpx", "comtypes"):
        logging.getLogger(name).setLevel(logging.WARNING)
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "InferniDiscordOverlay")
    if ctypes.get_last_error() == 183:
        return print("The overlay is already running.")
    for f in (user32.GetWindow, user32.GetAncestor, user32.GetForegroundWindow):
        f.restype = wintypes.HWND
    s = Shared(Settings(t.ROOT / "data" / "overlay.json"))
    for work in (lambda: watch(s), lambda: asyncio.run(ai_loop(s)), lambda: Keys(s).run()):
        threading.Thread(target=work, daemon=True).start()
    print("Inferni overlay is on. Look for the T at the top of Discord. Close this window to stop.")
    try:
        View(s).root.mainloop()
    except KeyboardInterrupt:
        pass
    s.stop.set()
    time.sleep(0.2)


if __name__ == "__main__":
    main()
