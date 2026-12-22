"""The overlay for the normal Discord app: the rules that don't need a Discord window."""
import asyncio
import json

import pytest

from bot import glossary
from bot import translate as t
from bot.overlay import Settings, already, leave_alone, place
from bot.words import already_in
from bot.screen import clean, overlap, row_ids

LINE = 20


def lines(need):
    """Text that is `need` pixels long on one line."""
    return lambda w: -(-need // w)


def test_short_message_gets_its_english_beside_it():
    how, box = place((100, 50, 300, 72), 1500, 250, lines(250), LINE)
    assert how == "beside" and box == (314, 50, 564, 70)


def test_no_room_beside_covers_the_message():
    how, box = place((100, 50, 900, 72), 950, 700, lines(700), LINE)
    assert how == "cover" and box[0] == 100 and box[2] <= 950 and box[3] >= 72


def test_never_taller_than_the_message_when_beside():
    # There is some room, but the English would need three lines next to a one-line message.
    how, _ = place((100, 50, 700, 72), 1000, 700, lines(700), LINE)
    assert how == "cover"


def test_our_own_text_is_sent_not_translated_again():
    assert already("Ciao, come stai?", "Ciao, come stai?")
    assert already("ciao come stai", "Ciao, come stai?")
    assert already("Ciao bello, come stai oggi?", "Ciao, come stai oggi?")  # one word changed by hand
    assert not already("See you at nine", "Ciao, come stai?")
    assert not already("hello", "")


@pytest.mark.parametrize("text", ["", "/play song", "https://example.com/a", ":smile:", "@Anna", "👍", "123"])
def test_enter_is_left_to_discord(text):
    assert leave_alone(text)


@pytest.mark.parametrize("text", ["ok", "@Anna are you there?", "look https://example.com"])
def test_words_are_translated(text):
    assert not leave_alone(text)


@pytest.mark.parametrize("text, lang", [
    ("Ciao, come stai?", "Italian"), ("Va bene, ci vediamo domani", "Italian"), ("Cześć, będę jutro", "Polish"),
    ("Ja", "Dutch"), ("Ik kom morgen ook naar het feest", "Flemish"), ("Je suis là demain", "Belgian French"),
    ("Kommst du heute Abend mit?", "German")])
def test_a_reply_already_in_their_language_goes_out_as_it_is(text, lang):
    assert already_in(text, lang)


@pytest.mark.parametrize("text, lang", [
    ("See you tomorrow", "Italian"), ("u comin l8r", "Italian"), ("I love ciao bella pizza", "Italian"), ("co-op?", "Polish"), ("yo bro", "Spanish"), ("na mate", "Polish"), ("no", "Italian"),
    ("was that you in the ship?", "German"), ("in", "German"), ("Dank meme", "Dutch"), ("Ciao, come stai?", "Polish"),
    ("What does ich bin mean in German?", "German"), ("hola amigos where are you going", "Spanish"),
    ("Ciao", None), ("Ciao", "Klingon"), ("lol", "Italian"), ("👍", "Italian")])
def test_english_or_unsure_is_still_translated(text, lang):
    assert not already_in(text, lang)


def test_ids_and_text():
    assert row_ids("chat-messages-11-22") == ("11", "22")
    assert row_ids("chat-messages-list") is None
    assert clean("﻿\n") == "" and clean("ciao (edited)") == "ciao"
    assert overlap((0, 0, 10, 10), (5, 5, 20, 8)) == (5, 5, 10, 8)


def test_settings_survive_a_restart_and_a_broken_file(tmp_path):
    f = tmp_path / "overlay.json"
    s = Settings(f)
    s.langs["My server"], s.style, s.on = "Italian", "polite", False
    s.save()
    again = Settings(f)
    assert (again.langs, again.style, again.on) == ({"My server": "Italian"}, "polite", False)
    f.write_text("{broken", "utf-8")
    assert Settings(f).on


def test_teach(tmp_path):
    glossary.teach("see you", "a dopo", "Italian", tmp_path)
    glossary.teach("thanks", "grazie", "Italian", tmp_path)
    assert glossary.phrases("Italian", tmp_path) == [("see you", "a dopo"), ("thanks", "grazie")]
    with pytest.raises(ValueError):
        glossary.teach("x", " ", "Italian", tmp_path)


def test_suggest_reads_the_answer_and_survives_nonsense(monkeypatch):
    answer = {"raw": json.dumps({"replies": [{"en": "Yes", "text": "Sì"}, {"en": "", "text": "x"}]})}

    async def _ask(prompt, as_json=False, model=None):
        return answer["raw"]
    monkeypatch.setattr(t, "_ask", _ask)
    assert asyncio.run(t.suggest(["Anna: vieni?"], "Italian")) == [{"en": "Yes", "text": "Sì"}]
    for bad in (None, "not json", "[]", '{"replies": ["a"]}'):
        answer["raw"] = bad
        assert asyncio.run(t.suggest(["Anna: vieni?"], "Italian")) == []
