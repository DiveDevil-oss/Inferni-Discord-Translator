import asyncio

import numpy as np

from bot import translate as t
from bot.bursts import Bursts


def test_quick_messages_share_one_card():
    b = Bursts(window=15)
    one = b.add(1, 7, 100, "Ciao", now=0)
    two = b.add(1, 7, 101, "come va?", now=5)
    assert one is two and one.text() == "Ciao\ncome va?"
    assert b.add(1, 8, 102, "altro", now=6) is not one          # someone else: own card
    assert b.add(1, 7, 103, "dopo", now=40) is not one          # after a pause: new card


def test_edit_and_delete_follow_the_card():
    b = Bursts()
    burst = b.add(1, 7, 100, "Ciao", now=0)
    b.add(1, 7, 101, "come va?", now=1)
    b.set_card(burst, 900)
    assert b.edit(101, "come stai?") is burst and burst.text() == "Ciao\ncome stai?"
    b.remove(100)
    assert burst.first_id == 101 and burst.text() == "come stai?"
    b.card_gone(900)
    assert burst.card_id is None
    b.remove(101)
    assert burst.text() == ""


def test_translategemma_path(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "READ_MODEL", "translategemma:4b")
    seen = {}

    async def _ask(prompt, as_json=False, model=None):
        seen["prompt"], seen["model"] = prompt, model
        return "Shall we play tonight?"
    monkeypatch.setattr(t, "_ask", _ask)
    r = asyncio.run(t.to_english("Giochiamo stasera? Ci sono anche io"))
    assert r["language"] == "Italian" and r["english"] == "Shall we play tonight?" and not r["skip"]
    assert "Italian (it) to English (en)" in seen["prompt"] and seen["model"] == "translategemma:4b"
    assert asyncio.run(t.to_english("are you on tonight or not mate"))["skip"]


def test_flag_translation(monkeypatch):
    t._cache.clear()

    async def _ask(prompt, as_json=False, model=None):
        assert "into natural, everyday Italian" in prompt
        return "Ci vediamo stasera"
    monkeypatch.setattr(t, "_ask", _ask)
    assert asyncio.run(t.translate_to("See you tonight", "Italian")) == {"text": "Ci vediamo stasera"}


def test_flags_map_to_languages():
    from bot.main import FLAG_LANGS
    assert FLAG_LANGS["🇮🇹"] == "Italian" and FLAG_LANGS["🇬🇧"] == "English"


def test_voice_cuts_at_pauses():
    from bot.voice import Segmenter, CHUNK
    s = Segmenter()
    quiet, loud = np.zeros(CHUNK, np.float32), np.full(CHUNK, 0.1, np.float32)
    outs = [s.feed(c) for c in [quiet] * 5 + [loud] * 10 + [quiet] * 7]
    got = [o for o in outs if o is not None]
    assert len(got) == 1 and len(got[0]) == CHUNK * (3 + 10 + 7)
    assert all(s.feed(c) is None for c in [loud] * 2 + [quiet] * 7)  # a cough is ignored
