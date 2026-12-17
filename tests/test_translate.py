import asyncio

from bot import translate as t
from bot.channels import Channels
from bot.main import card


def fake(answer):
    async def _ask(prompt, as_json=False, model=None):
        return answer
    return _ask


def run(coro):
    return asyncio.run(coro)


def test_obvious_english_never_reaches_the_ai():
    assert not t.worth_checking("are you coming to the raid tonight?")
    assert not t.worth_checking("lol")
    assert not t.worth_checking("https://example.com 😂")


def test_other_languages_are_checked():
    assert t.worth_checking("Cześć, co słychać?")
    assert t.worth_checking("Kommst du heute Abend mit?")
    assert t.worth_checking("Hoe gaat het met je?")


def test_polish_is_translated(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "Polish", "english": "Hi Alex, how are you?"}'))
    r = run(t.to_english("Cześć Alex, co słychać?"))
    assert r == {"language": "Polish", "english": "Hi Alex, how are you?", "skip": False}


def test_english_is_skipped(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "English", "english": "see you"}'))
    assert run(t.to_english("see you mate"))["skip"] is True


def test_unchanged_text_is_skipped(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "Polish", "english": "Kasia"}'))
    assert run(t.to_english("Kasia"))["skip"] is True


def test_ai_off_is_quiet(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake(None))
    r = run(t.to_english("Hej, hur mår du?"))
    assert r["skip"] and r["resting"]


def test_say_gives_text_and_meaning(monkeypatch):
    t._cache.clear()
    answers = iter(["Dzięki!", "Thanks!"])

    async def _ask(prompt, as_json=False, model=None):
        return next(answers)
    monkeypatch.setattr(t, "_ask", _ask)
    assert run(t.from_english("Thank you", "Polish")) == {"text": "Dzięki!", "back": "Thanks!"}


def test_card():
    assert card("Polish", "Hi") == "-# 🇵🇱 Polish → English\nHi"
    assert card("Klingon", "Hi").startswith("-# 🌐")


def test_channels_saved(tmp_path):
    f = tmp_path / "c.json"
    c = Channels(f, everywhere=True)
    assert c.active(1)
    c.set(1, False)
    assert not Channels(f, everywhere=True).active(1)
    c2 = Channels(tmp_path / "d.json", everywhere=False)
    assert not c2.active(5)
    c2.set(5, True)
    assert c2.active(5)


def test_server_from_window_title():
    from bot.replies import server_of
    assert server_of("#generale | Amici Italiani - Discord") == "Amici Italiani"
    assert server_of("@marco - Discord") == "@marco"
    assert server_of("") == "Discord"


def test_language_per_server(tmp_path):
    from bot.replies import Languages
    f = tmp_path / "l.json"
    langs = Languages(f, default="Italian")
    assert langs.get("Amici") == "Italian"
    assert langs.next("Amici") == "Polish"
    assert Languages(f, default="Italian").get("Amici") == "Polish"
    assert Languages(f, default="Italian").get("Other") == "Italian"


def test_glossary_and_phrases(tmp_path):
    from bot.glossary import prompt_notes
    (tmp_path / "glossary.txt").write_text("# names\nInferni\nRaid Boss\n", "utf-8")
    (tmp_path / "italian-phrases.md").write_text("- See you later => Ci vediamo dopo\n", "utf-8")
    notes = prompt_notes("Italian", tmp_path)
    assert "Inferni, Raid Boss" in notes and "See you later => Ci vediamo dopo" in notes
    assert "=>" not in prompt_notes(None, tmp_path)


def test_web_incoming(monkeypatch):
    from aiohttp.test_utils import TestClient, TestServer
    from bot import web
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "Italian", "english": "Shall we play tonight?"}'))

    async def go():
        async with TestClient(TestServer(web.make_app())) as c:
            r = await (await c.post("/incoming", json={"text": "Giochiamo stasera?"})).json()
            e = await (await c.post("/incoming", json={"text": "are you on tonight?"})).json()
            return r, e
    r, e = run(go())
    assert r["english"] == "Shall we play tonight?" and not r["skip"]
    assert e["skip"]
