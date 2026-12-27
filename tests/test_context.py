"""Earlier messages as context, short messages, waiting for the AI, and the flag limit. No AI needed."""
import asyncio

import httpx
import pytest

from bot import translate as t
from bot.context import History, Limit
from bot.words import hinted_language
from tests.realism.fake_discord import START, Server


@pytest.mark.parametrize("text", [
    "ciao", "grazie", "Danke!", "dzięki", "komm her", "we zijn in de game", "so was will man", "ok andiamo",
    "was will er", "はい", "да", "c'est bon", "ja ik ook"])
def test_short_foreign_messages_are_checked(text):
    assert t.worth_checking(text)


@pytest.mark.parametrize("text", [
    "ok", "ja", "lol", "hey", "ok lol", "what is this", "I will be there", "we are in the game now", "nice one mate",
    "see you there", "<@123> 😂", "that was so good", "can you help me with this"])
def test_english_never_reaches_the_ai(text):
    assert not t.worth_checking(text)


def test_short_words_name_their_language():
    assert hinted_language("ciao") == ("Italian", "it")
    assert hinted_language("danke") == ("German", "de")
    assert hinted_language("blub") is None


def test_history_is_near_in_time_and_in_order():
    minute = 60_000 << 22
    h = History()
    h.add(1, START, "Anna", "too old")
    for i in range(7):
        h.add(1, START + (20 + i) * minute, "Anna", f"line {i}")
    h.add(2, START + 26 * minute, "Tom", "other channel")
    now = START + 27 * minute
    assert h.before(1, now) == [f"Anna: line {i}" for i in range(2, 7)]
    h.remove(1, START + 26 * minute)
    h.edit(1, START + 25 * minute, "edited")
    assert h.before(1, now)[-1] == "Anna: edited"
    assert h.before(1, START + 19 * minute) == []


def test_limit_per_person():
    one = Limit(times=2, seconds=30)
    assert one.allow(1, 0) and one.allow(1, 1) and not one.allow(1, 2)
    assert one.allow(2, 2)
    assert one.allow(1, 31)


def ai(monkeypatch, prompts, up):
    async def _ask(prompt, as_json=False, model=None):
        prompts.append(prompt)
        return '{"language": "Italian", "english": "I sank it"}' if up[0] else None

    async def health():
        return {"ai": up[0], "model": "x"}
    monkeypatch.setattr(t, "_ask", _ask)
    monkeypatch.setattr(t, "health", health)
    monkeypatch.setattr(t, "READ_MODEL", "x")
    t._cache.clear()


def test_the_ai_sees_the_messages_before(monkeypatch, tmp_path):
    prompts = []
    ai(monkeypatch, prompts, [True])

    async def go():
        s = Server(tmp_path)
        await s.say("Anna", "the red sloop is following us")
        msg = await s.say("Marco", "L'ho affondata io")
        return s.card(msg)
    assert "I sank it" in asyncio.run(go())
    assert "Anna: the red sloop is following us" in prompts[0]
    assert "Marco: " not in prompts[0]


def test_missed_messages_are_translated_when_the_ai_is_back(monkeypatch, tmp_path):
    up = [False]
    ai(monkeypatch, [], up)

    async def go():
        s = Server(tmp_path)
        one, two, gone = [await s.say(w, f"L'ho affondata {w}") for w in ("Anna", "Marco", "Tom")]
        await s.bot.retry_waiting()
        assert not s.channel.cards and len(s.bot.waiting) == 3
        s.bot.bursts.remove(gone.id)  # deleted while waiting
        up[0] = True
        await s.bot.retry_waiting()
        assert s.card(one) and s.card(two) and len(s.channel.cards) == 2
        assert not s.bot.waiting
    asyncio.run(go())


def test_a_message_the_ai_cannot_do_is_dropped(monkeypatch, tmp_path):
    ai(monkeypatch, [], [False])

    async def still_up():
        return {"ai": True, "model": "x"}
    monkeypatch.setattr(t, "health", still_up)

    async def go():
        s = Server(tmp_path)
        await s.say("Anna", "L'ho affondata")
        for _ in range(6):
            await s.bot.retry_waiting()
        assert not s.bot.waiting
    asyncio.run(go())


def test_flag_spam_is_limited(monkeypatch, tmp_path):
    prompts = []
    ai(monkeypatch, prompts, [True])

    async def go():
        s = Server(tmp_path)
        msg = await s.say("Anna", "see you there at the island")
        for flag in "🇮🇹 🇵🇱 🇩🇪 🇸🇪 🇳🇱 🇫🇷 🇷🇴".split():
            await s.react("Tom", msg, flag)
        assert len(s.answers(msg)) == 5
        await s.react("Anna", msg, "🇪🇸")
        assert len(s.answers(msg)) == 6
    asyncio.run(go())


def test_the_loaded_size_of_the_model_is_reused():
    def ollama(_req):
        return httpx.Response(200, json={"models": [{"name": "big:1", "context_length": 32768}]})

    async def go(handler, model):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await t._context_size(c, model)
    assert asyncio.run(go(ollama, "big:1")) == 32768
    assert asyncio.run(go(ollama, "other")) == t.NUM_CTX >= 32768 or t.os.getenv("OLLAMA_NUM_CTX")
    assert asyncio.run(go(lambda _r: httpx.Response(500), "big:1")) == t.NUM_CTX
