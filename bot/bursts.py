"""Quick messages from one person in one channel share a single English card (idea from discord-local-translator).
The card follows edits and deletes of the messages in it."""
from __future__ import annotations

import asyncio
import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field

WINDOW = float(os.getenv("BURST_WINDOW_SECONDS", "15"))


@dataclass
class Burst:
    channel_id: int
    author_id: int
    first_id: int
    texts: "OrderedDict[int, str]" = field(default_factory=OrderedDict)  # message id -> text, in order
    card_id: int | None = None
    last: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def text(self) -> str:
        return "\n".join(t for t in self.texts.values() if t)


class Bursts:
    def __init__(self, window: float = WINDOW, keep: int = 1000):
        self.window, self.keep = window, keep
        self.by_msg: OrderedDict[int, Burst] = OrderedDict()
        self.open: dict[tuple[int, int], Burst] = {}  # (channel, author) -> newest burst
        self.by_card: dict[int, Burst] = {}

    def add(self, channel_id: int, author_id: int, msg_id: int, text: str, now: float | None = None) -> Burst:
        now = time.monotonic() if now is None else now
        b = self.open.get((channel_id, author_id))
        if b is None or now - b.last > self.window or not b.texts:
            b = Burst(channel_id, author_id, msg_id)
            self.open[(channel_id, author_id)] = b
        b.texts[msg_id] = text
        b.last = now
        self.by_msg[msg_id] = b
        while len(self.by_msg) > self.keep:  # forget old ones; edits to very old messages are then ignored
            _, old = self.by_msg.popitem(last=False)
            if old.card_id and all(m not in self.by_msg for m in old.texts):
                self.by_card.pop(old.card_id, None)
        return b

    def get(self, msg_id: int) -> Burst | None:
        return self.by_msg.get(msg_id)

    def edit(self, msg_id: int, text: str) -> Burst | None:
        b = self.by_msg.get(msg_id)
        if b:
            b.texts[msg_id] = text
        return b

    def remove(self, msg_id: int) -> Burst | None:
        b = self.by_msg.pop(msg_id, None)
        if b:
            b.texts.pop(msg_id, None)
            if b.texts and msg_id == b.first_id:
                b.first_id = next(iter(b.texts))
        return b

    def set_card(self, b: Burst, card_id: int | None) -> None:
        if b.card_id:
            self.by_card.pop(b.card_id, None)
        b.card_id = card_id
        if card_id:
            self.by_card[card_id] = b

    def card_gone(self, card_id: int) -> None:
        b = self.by_card.pop(card_id, None)
        if b:
            b.card_id = None
