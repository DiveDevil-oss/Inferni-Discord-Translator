"""A log of translations, so wrong ones can be found and taught later: data/translations.jsonl.

Chat text is private: it stays on this PC, is never in git and is kept 14 days at most.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

log = logging.getLogger("inferni")

FILE: Path | None = Path(__file__).resolve().parent.parent / "data" / "translations.jsonl"  # None = off (tests)
KEEP = 1000
KEEP_DAYS = 14
_lock = threading.Lock()


def load() -> list[dict]:
    """Every line that can be read, old ones too."""
    if FILE is None or not FILE.exists():
        return []
    out = []
    for line in FILE.read_text("utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def record(kind: str, lang: str, source: str, result: str | None, back: str | None = None) -> None:
    """kind 'in' = their message into English, 'out' = your English into their language (back = what it says).
    A log that can't be written must never stop a translation."""
    if FILE is None or not result:
        return
    try:
        with _lock:
            items = load()
            if any((i.get("kind"), i.get("source"), i.get("result")) == (kind, source, result) for i in items):
                return
            now = time.time()
            item = {"at": round(now), "time": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "kind": kind,
                    "lang": lang, "source": source, "result": result, "back": back or ""}
            keep = [i for i in items if i.get("at", 0) >= now - KEEP_DAYS * 86400][-(KEEP - 1):]
            FILE.parent.mkdir(exist_ok=True)
            if len(keep) == len(items):
                with FILE.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
            else:
                tmp = FILE.with_suffix(".tmp")
                tmp.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in keep + [item]), "utf-8")
                tmp.replace(FILE)
    except OSError as e:
        log.warning("Could not write the translation log: %s", e)
