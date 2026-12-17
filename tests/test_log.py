import asyncio
import json
import time

from bot import glossary, history_log, translate as t


def fake(answer, asked=None):
    async def _ask(prompt, as_json=False, model=None):
        if asked is not None:
            asked.append(prompt)
        return answer
    return _ask


def test_taught_phrases_help_reading(monkeypatch, tmp_path):
    glossary.teach("Who are you with?", "Met wie ben je?", "Dutch", tmp_path)
    glossary.teach("thanks", "grazie", "Italian", tmp_path)
    notes = glossary.known("met wie ben je ehh", tmp_path)
    assert '"Met wie ben je?" means "Who are you with?"' in notes and "grazie" not in notes
    assert glossary.known("Kommst du heute?", tmp_path) == ""

    asked = []
    t._cache.clear()
    monkeypatch.setattr(t, "known", lambda text: glossary.known(text, tmp_path))
    monkeypatch.setattr(t, "_ask", fake('{"language": "Dutch", "english": "Who are you with?"}', asked))
    asyncio.run(t.to_english("Met wie ben je ehh"))
    assert '"Met wie ben je?" means "Who are you with?"' in asked[0]


def test_a_short_lesson_stays_out_of_longer_messages(tmp_path):
    glossary.teach("all good", "is goed", "Dutch", tmp_path)
    assert "In Dutch" in glossary.known("is goed man", tmp_path)
    assert glossary.known("het is best goed", tmp_path) == ""


def test_best_match_wins_when_many_are_taught(tmp_path):
    glossary.teach("Who are you with?", "Met wie ben je?", "Dutch", tmp_path)
    for n in range(60):
        glossary.teach(f"number {n}", f"met wie ben {n}", "Dutch", tmp_path)
    assert "Who are you with?" in glossary.known("met wie ben je", tmp_path)


def test_translations_are_logged_once(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "Dutch", "english": "all good"}'))
    asyncio.run(t.to_english("is goed"))
    t._cache.clear()
    asyncio.run(t.to_english("is goed"))
    asyncio.run(t.to_english("is prima", log=False))
    monkeypatch.setattr(t, "_ask", fake("Tot straks"))
    asyncio.run(t.from_english("See you later", "Dutch"))
    got = [(i["kind"], i["lang"], i["source"], i["result"]) for i in history_log.load()]
    assert got == [("in", "Dutch", "is goed", "all good"), ("out", "Dutch", "See you later", "Tot straks")]


def test_english_is_not_logged(monkeypatch):
    t._cache.clear()
    monkeypatch.setattr(t, "_ask", fake('{"language": "English", "english": "see you"}'))
    asyncio.run(t.to_english("see you mate"))
    assert history_log.load() == []


def test_old_and_broken_lines_go(monkeypatch):
    old = {"at": time.time() - 15 * 86400, "kind": "in", "source": "oud", "result": "old"}
    history_log.FILE.write_text(json.dumps(old) + "\nbroken\n", "utf-8")
    history_log.record("in", "Dutch", "nieuw", "new")
    assert [i["source"] for i in history_log.load()] == ["nieuw"]
    monkeypatch.setattr(history_log, "KEEP", 3)
    for n in range(5):
        history_log.record("in", "Dutch", f"bericht {n}", f"message {n}")
    assert [i["source"] for i in history_log.load()] == ["bericht 2", "bericht 3", "bericht 4"]


def test_a_log_that_cannot_be_written_stops_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(history_log, "FILE", tmp_path)  # a folder, not a file
    history_log.record("in", "Dutch", "hoi", "hi")
