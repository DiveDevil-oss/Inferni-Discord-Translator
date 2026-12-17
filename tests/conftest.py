import pytest

from bot import history_log


@pytest.fixture(autouse=True)
def own_log(monkeypatch, tmp_path):
    """Tests never write in the real translation log."""
    monkeypatch.setattr(history_log, "FILE", tmp_path / "translations.jsonl")
