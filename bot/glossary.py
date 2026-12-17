"""Words never to translate (data/glossary.txt) and phrases you've taught it (data/<language>-phrases.md)."""
from __future__ import annotations

from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def keep_words(data: Path = DATA) -> list[str]:
    f = data / "glossary.txt"
    if not f.exists():
        return []
    return [w.strip() for w in f.read_text("utf-8").splitlines() if w.strip() and not w.lstrip().startswith("#")][:200]


def phrases(lang: str, data: Path = DATA) -> list[tuple[str, str]]:
    f = data / f"{lang.lower().replace(' ', '-')}-phrases.md"
    if not f.exists():
        return []
    out = []
    for line in f.read_text("utf-8").splitlines():
        if line.startswith("- ") and " => " in line:
            en, other = line[2:].split(" => ", 1)
            out.append((en.strip(), other.strip()))
    return out[-40:]


def teach(en: str, other: str, lang: str, data: Path = DATA) -> None:
    """Remember how something is really said: one more line in data/<language>-phrases.md."""
    en, other = " ".join(en.split()), " ".join(other.split())
    if not en or not other or "=>" in en + other:
        raise ValueError("Both parts are needed")
    f = data / f"{lang.lower().replace(' ', '-')}-phrases.md"
    new = not f.exists()
    gap = "" if new or f.read_text("utf-8").endswith("\n") else "\n"
    with f.open("a", encoding="utf-8") as fh:
        fh.write((f"# {lang} phrases\n\nOne per line: `- English => {lang}`.\n\n" if new else gap) + f"- {en} => {other}\n")


def prompt_notes(lang: str | None = None, data: Path = DATA) -> str:
    """Extra lines for the AI prompt."""
    notes = ""
    words = keep_words(data)
    if words:
        notes += "\nNever translate these names and terms, keep them exactly as written: " + ", ".join(words) + "\n"
    if lang:
        ex = phrases(lang, data)
        if ex:
            notes += (f"\nThis is how their friends really say things (English => {lang}). Follow this style:\n"
                      + "\n".join(f"{a} => {b}" for a, b in ex) + "\n")
    return notes
