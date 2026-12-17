"""The last few messages of each channel, so the AI knows what 'it' or 'she' means, and a limit per person.
Only kept in memory, on this PC, and gone when the bot stops."""
from __future__ import annotations

import time
from collections import OrderedDict, deque

MESSAGES = 5        # how many earlier messages the AI sees
MINUTES = 15        # older ones are about something else
KEEP = 50           # per channel
LINE = 200          # longest piece of one earlier message


def line(author: str, text: str) -> str:
    return f"{author}: {' '.join(text.split())[:LINE]}"


def minutes_apart(older_id: int, newer_id: int) -> float:
    """Discord message ids contain the time they were sent."""
    return ((newer_id >> 22) - (older_id >> 22)) / 60000


class History:
    def __init__(self):
        self.channels: dict[int, OrderedDict[int, tuple[str, str]]] = {}

    def add(self, channel_id: int, msg_id: int, author: str, text: str) -> None:
        seen = self.channels.setdefault(channel_id, OrderedDict())
        seen[msg_id] = (author, text)
        while len(seen) > KEEP:
            seen.popitem(last=False)

    def edit(self, channel_id: int, msg_id: int, text: str) -> None:
        seen = self.channels.get(channel_id, {})
        if msg_id in seen:
            seen[msg_id] = (seen[msg_id][0], text)

    def remove(self, channel_id: int, msg_id: int) -> None:
        self.channels.get(channel_id, {}).pop(msg_id, None)

    def before(self, channel_id: int, msg_id: int) -> list[str]:
        """Up to MESSAGES lines ('Anna: ...') sent shortly before this message, oldest first."""
        seen = self.channels.get(channel_id, {})
        near = [line(*seen[m]) for m in sorted(seen) if m < msg_id and minutes_apart(m, msg_id) <= MINUTES]
        return near[-MESSAGES:]


class Limit:
    """At most `times` per `seconds` for each person, so nobody can keep the graphics card busy."""

    def __init__(self, times: int = 5, seconds: float = 30.0):
        self.times, self.seconds = times, seconds
        self.used: dict[int, deque[float]] = {}

    def allow(self, user_id: int, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if len(self.used) > 1000:
            self.used = {u: d for u, d in self.used.items() if d and now - d[-1] < self.seconds}
        recent = self.used.setdefault(user_id, deque())
        while recent and now - recent[0] >= self.seconds:
            recent.popleft()
        if len(recent) >= self.times:
            return False
        recent.append(now)
        return True
