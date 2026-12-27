"""Reads the messages Discord shows on screen, and where they are, the way a screen reader does (Windows UI
Automation). Discord itself is not changed, no files of it are touched and nothing is sent to it from here."""
from __future__ import annotations

import ctypes
import re
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, field

ID, NAME, KIND, RECT = 30011, 30005, 30003, 30001   # UI Automation property numbers
TEXT, IMAGE, EDIT = 50020, 50006, 50004             # control types
TEXT_PATTERN = 10014
EDITED = re.compile(r"\s*\((edited|bearbeitet|modificato)\)\s*$", re.I)

Box = tuple[int, int, int, int]   # left, top, right, bottom, in screen pixels


@dataclass
class Message:
    id: str
    author: str
    text: str
    box: Box          # just the words
    row_right: int    # how far the chat column goes
    view: Box         # the part of the chat that is visible


@dataclass
class Screen:
    title: str = ""
    channel: str = ""
    window: Box = (0, 0, 0, 0)
    messages: list[Message] = field(default_factory=list)
    composer: Box | None = None


def row_ids(automation_id: str) -> tuple[str, str] | None:
    """'chat-messages-<channel>-<message>' -> (channel, message)."""
    m = re.fullmatch(r"chat-messages-(\d+)-(\d+)", automation_id)
    return (m[1], m[2]) if m else None


def overlap(a: Box, b: Box) -> Box:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def clean(text: str) -> str:
    """The words without '(edited)' and the invisible characters Discord puts in an empty box."""
    return EDITED.sub("", re.sub(r"[\ufeff\u200b\u2060]", "", text)).strip()


user32 = ctypes.WinDLL("user32", use_last_error=True) if hasattr(ctypes, "WinDLL") else None


def title_of(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def find_discord() -> int | None:
    """The main Discord window (desktop app, PTB or Canary), if it is open."""
    found: list[int] = []
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(wintypes.HWND(hwnd), name, 64)
        if name.value != "Chrome_WidgetWin_1" or not user32.IsWindowVisible(wintypes.HWND(hwnd)) or not title_of(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        proc = kernel32.OpenProcess(0x1000, False, pid.value)
        if proc:
            path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(proc), 0, path, ctypes.byref(size))
            kernel32.CloseHandle(wintypes.HANDLE(proc))
            if re.fullmatch(r"discord(ptb|canary)?\.exe", path.value.rsplit("\\", 1)[-1].lower()):
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(each, 0)
    return found[0] if found else None


_starting = threading.Lock()   # Windows sometimes refuses two threads that start reading at the same moment


class Reader:
    """Make and use one in a single thread."""

    def __init__(self):
        for left in range(4, -1, -1):
            try:
                with _starting:
                    return self._start()
            except Exception:   # a COMError
                if not left:
                    raise
                time.sleep(0.5)

    def _start(self):
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self.U = U
        self.uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        self.walker = self.uia.RawViewWalker
        self.deep = self._request(7)      # an element and everything in it
        self.flat = self._request(1)      # just the element
        self.parts = {k: self.uia.CreatePropertyConditionEx(ID, k, 2)
                      for k in ("chat-messages-", "message-content-", "message-username-", "autocomplete")}
        edit = self.uia.CreatePropertyCondition(KIND, EDIT)
        # Every search walks all of Discord, and Discord has to answer it. So: two searches a look, not four.
        self.rows_and_box = self.uia.CreateOrCondition(self.parts["chat-messages-"], edit)
        self.names_and_words = self.uia.CreateOrCondition(self.parts["message-username-"], self.parts["message-content-"])
        self.words: dict[tuple, tuple[float, str, int, int, int, int]] = {}
        self.views: dict[tuple, tuple[float, Box]] = {}
        self.composer = None

    def _request(self, scope: int):
        r = self.uia.CreateCacheRequest()
        for p in (ID, NAME, KIND, RECT):
            r.AddProperty(p)
        r.TreeScope, r.TreeFilter = scope, self.uia.RawViewCondition
        return r

    @staticmethod
    def _box(e) -> Box:
        b = e.CachedBoundingRectangle
        return b.left, b.top, b.right, b.bottom

    @staticmethod
    def _each(found):
        return [found.GetElement(i) for i in range(found.Length)] if found else []

    def _words(self, e, key: str) -> tuple[str, Box]:
        """The text of a message and the box around its words (the element itself can be as wide as the chat)."""
        box = self._box(e)
        k = (key, box[2] - box[0], box[3] - box[1])
        known = self.words.get(k)
        if not known or time.monotonic() - known[0] > 3:
            out, boxes = [], []

            def walk(node):
                for c in self._each(node.GetCachedChildren()):
                    if c.CachedControlType in (TEXT, IMAGE) and c.CachedName:
                        out.append(c.CachedName)
                        boxes.append(self._box(c))
                    else:
                        walk(c)

            walk(e)
            boxes = [b for b in boxes if b[2] > b[0]] or [box]
            known = (time.monotonic(), clean("".join(out)),
                     min(b[0] for b in boxes) - box[0], min(b[1] for b in boxes) - box[1],
                     max(b[2] for b in boxes) - box[0], max(b[3] for b in boxes) - box[1])
            if len(self.words) > 3000:
                self.words.clear()
            self.words[k] = known
        _, text, l, t, r, b = known
        return text, (box[0] + l, box[1] + t, box[0] + r, box[1] + b)

    def _view(self, row, window: Box) -> Box:
        """The visible part of the chat: what every parent of this row leaves open."""
        box = self._box(row)
        key = (box[0], box[2], window)
        known = self.views.get(key)
        if known and time.monotonic() - known[0] < 2:
            return known[1]
        view, e = window, row
        for _ in range(40):
            e = self.walker.GetParentElementBuildCache(e, self.flat)
            if not e:
                break
            b = self._box(e)
            if b[2] > b[0] and b[3] > b[1]:
                view = overlap(view, b)
        if len(self.views) > 50:
            self.views.clear()
        self.views[key] = (time.monotonic(), view)
        return view

    def look(self, hwnd: int) -> Screen:
        r = wintypes.RECT()
        user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
        s = Screen(title=title_of(hwnd), window=(r.left, r.top, r.right, r.bottom))
        root = self.uia.ElementFromHandle(hwnd)
        rows, edits = {}, []
        for e in self._each(root.FindAllBuildCache(4, self.rows_and_box, self.flat)):
            ids = row_ids(e.CachedAutomationId or "")
            if ids:
                rows[ids[1]] = (ids[0], self._box(e), e)
            elif e.CachedControlType == EDIT:
                edits.append(e)
        names: dict[str, list] = {}
        contents: dict[str, list] = {}
        for e in self._each(root.FindAllBuildCache(4, self.names_and_words, self.deep)) if rows else []:
            name = e.CachedAutomationId
            if name.startswith("message-username-"):
                names.setdefault(name[17:], []).append((self._box(e), e))
            else:
                contents.setdefault(name[16:], []).append(e)
        author = ""
        for mid, (channel, row, el) in sorted(rows.items(), key=lambda kv: (kv[1][1][0], kv[1][1][1])):
            inside = lambda b: row[1] - 2 <= b[1] and b[3] <= row[3] + 2 and row[0] - 2 <= b[0] <= row[2]  # noqa: E731,B023
            for b, e in names.get(mid, []):
                if inside(b):
                    author = self._words(e, "name" + mid)[0] or author
            # A reply also shows a little copy of the message it answers. That copy has another message's id.
            e = next((c for c in contents.get(mid, []) if inside(self._box(c))), None)
            if e is None:
                continue
            text, box = self._words(e, mid)
            s.channel = channel
            s.messages.append(Message(mid, author, text, box, row[2], self._view(el, s.window)))
        s.messages.sort(key=lambda m: int(m.id))
        self.composer = None
        for e in edits:
            b = self._box(e)
            if s.messages and b[1] >= s.messages[-1].view[3] - 60 and b[2] - b[0] > 100:
                self.composer, s.composer = e, b
        return s

    def box_text(self) -> str | None:
        """What is typed in Discord's message box now. None: there is no box to read."""
        p = self.composer.GetCurrentPattern(TEXT_PATTERN) if self.composer else None
        return clean(p.QueryInterface(self.U.IUIAutomationTextPattern).DocumentRange.GetText(-1)) if p else None

    def picking(self, hwnd: int) -> bool:
        """Is Discord's @name, :emoji: or /command list open? Enter belongs to that list then."""
        return bool(self.uia.ElementFromHandle(hwnd).FindFirst(4, self.parts["autocomplete"]))
