"""A pretend Discord channel, so the real bot code can be tried without a server or a token."""
from __future__ import annotations

from types import SimpleNamespace

from bot.channels import Channels
from bot.main import Bot

START = 1_300_000_000_000_000_000  # a message id from 2024; ids contain the time


class Channel:
    def __init__(self, channel_id: int = 1):
        self.id, self.parent_id = channel_id, None
        self.messages: dict[int, object] = {}
        self.cards: dict[int, str] = {}      # card id -> text
        self.answers: dict[int, list[int]] = {}  # message id -> cards under it
        self.clock = START

    def next_id(self, seconds: float = 20) -> int:
        self.clock += int(seconds * 1000) << 22
        return self.clock

    def get_partial_message(self, msg_id: int):
        return Message(self, msg_id)

    async def fetch_message(self, msg_id: int):
        return self.messages[msg_id]


class Message:
    def __init__(self, channel: Channel, msg_id: int, author=None, content: str = ""):
        self.channel, self.id, self.author, self.content = channel, msg_id, author, content
        self.guild = SimpleNamespace(id=1)

    async def reply(self, body: str, **_):
        card = Message(self.channel, self.channel.next_id(0.1), content=body)
        self.channel.cards[card.id] = body
        self.channel.answers.setdefault(self.id, []).append(card.id)
        return card

    async def edit(self, content: str):
        self.channel.cards[self.id] = content

    async def delete(self):
        self.channel.cards.pop(self.id, None)


class Server:
    """One channel with the real bot in it."""

    def __init__(self, folder):
        self.channel = Channel()
        self.bot = Bot(Channels(folder / "channels.json"))
        self.bot.get_channel = lambda _id: self.channel
        self.people: dict[str, object] = {}
        add = self.bot.bursts.add  # chats are played faster than real life, so "quick messages" go by the chat's clock
        self.bot.bursts.add = lambda *a: add(*a, now=(self.channel.clock >> 22) / 1000)

    def person(self, name: str):
        return self.people.setdefault(name, SimpleNamespace(id=len(self.people) + 10, bot=False, display_name=name))

    async def say(self, who: str, text: str, seconds: float = 20) -> Message:
        msg = Message(self.channel, self.channel.next_id(seconds), self.person(who), text)
        self.channel.messages[msg.id] = msg
        await self.bot.on_message(msg)
        return msg

    async def react(self, who: str, msg: Message, emoji: str) -> None:
        await self.bot.on_raw_reaction_add(SimpleNamespace(
            emoji=emoji, guild_id=1, user_id=self.person(who).id, message_id=msg.id, channel_id=self.channel.id))

    def card(self, msg: Message) -> str | None:
        """The English card that belongs to this message (quick messages share one)."""
        burst = self.bot.bursts.get(msg.id)
        return self.channel.cards.get(burst.card_id) if burst and burst.card_id else None

    def answers(self, msg: Message) -> list[str]:
        return [self.channel.cards[c] for c in self.channel.answers.get(msg.id, []) if c in self.channel.cards]
