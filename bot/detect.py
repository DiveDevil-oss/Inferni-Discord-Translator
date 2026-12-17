"""Fast, offline language detection (lingua). Used with TranslateGemma, which needs to be told the source language."""
from __future__ import annotations

from functools import lru_cache

NAMES = ["English", "Italian", "Polish", "German", "Swedish", "Dutch", "French", "Romanian", "Spanish",
         "Portuguese", "Russian", "Ukrainian", "Turkish", "Czech", "Greek", "Finnish", "Hungarian", "Bulgarian",
         "Danish", "Arabic", "Hebrew", "Japanese", "Korean", "Chinese", "Hindi"]
NORWEGIAN = "Bokmal"  # lingua's name for Norwegian


@lru_cache(maxsize=1)
def _detector():
    from lingua import Language, LanguageDetectorBuilder
    langs = [getattr(Language, n.upper()) for n in NAMES + [NORWEGIAN]]
    return LanguageDetectorBuilder.from_languages(*langs).build()


def detect(text: str) -> tuple[str, str] | None:
    """('Italian', 'it') or None if unsure."""
    lang = _detector().detect_language_of(text)
    if lang is None:
        return None
    name = "Norwegian" if lang.name == "BOKMAL" else lang.name.title()
    return name, lang.iso_code_639_1.name.lower()
