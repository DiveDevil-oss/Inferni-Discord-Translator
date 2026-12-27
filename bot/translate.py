"""Translation with the local Ollama model (the same one Inferni Translator uses). Nothing leaves this PC."""
from __future__ import annotations

import json
import os
from collections import OrderedDict
from pathlib import Path

import httpx
from dotenv import load_dotenv

from . import history_log
from .glossary import known, prompt_notes
from .words import hinted_language, words as _words, worth_checking  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Windows tries "localhost" at an address where Ollama does not listen first: a quarter of a second for every message.
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/").replace("//localhost", "//127.0.0.1")
TLS = httpx.create_ssl_context()  # made once: making it again for every message took a tenth of a second
MODEL = os.getenv("OLLAMA_MODEL", "gemma4:12b")
REPLY_MODEL = os.getenv("REPLY_MODEL") or MODEL  # inferni-speaker, if you built it for the WhatsApp translator
# Model for reading messages. Set to translategemma:4b or translategemma:12b for a faster, translation-only model.
READ_MODEL = os.getenv("READ_MODEL") or MODEL

NAME = os.getenv("YOUR_NAME", "").strip()  # optional: lets the AI recognise your name
FRIEND = f"your English-speaking friend {NAME}" if NAME else "your English-speaking friend"
LANGUAGES = ["Italian", "Polish", "German", "Swedish", "Dutch", "Flemish", "Belgian French", "Romanian",
             "French", "Spanish", "Portuguese"]
STYLES = {
    "casual": "casual and friendly, like a native speaker chatting with friends on Discord",
    "polite": "warm but respectful, like a native speaker writing to people they do not know well",
}

CONTEXT = 4096  # tokens the AI can look at; plenty for a chat message
# The size to load the model with when it is asleep: the same as Inferni Translator for WhatsApp. A smaller one made that
# program load the model all over again.
NUM_CTX = max(int(os.getenv("OLLAMA_NUM_CTX") or 32768), CONTEXT)
_cache: OrderedDict[str, dict] = OrderedDict()


def _earlier(context: list[str] | None) -> str:
    """The messages sent just before, as a note for the AI."""
    if not context:
        return ""
    return ("\nEarlier messages in this chat. Use them only to understand who or what the message is about. Do not "
            "translate them, answer them or add anything from them:\n" + "\n".join(context) + "\n")


async def _context_size(client: httpx.AsyncClient, model: str) -> int:
    """Use the size the model is already loaded with. Asking for another size makes Ollama load it all over again,
    and with two programs sharing the AI it would do nothing else."""
    try:
        loaded = (await client.get(f"{OLLAMA_URL}/api/ps")).json().get("models", [])
        size = max([m.get("context_length") or 0 for m in loaded if m.get("name") in (model, f"{model}:latest")], default=0)
        return size if size >= CONTEXT else NUM_CTX
    except (httpx.HTTPError, ValueError, AttributeError):
        return NUM_CTX


async def _ask(prompt: str, as_json: bool = False, model: str | None = None) -> str | None:
    body = {"model": model or MODEL, "prompt": prompt, "stream": False, "keep_alive": "30m", "think": False,
            "options": {"temperature": 0.2}}
    if as_json:
        body["format"] = "json"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=2.0), verify=TLS) as client:
            body["options"]["num_ctx"] = await _context_size(client, body["model"])
            r = await client.post(f"{OLLAMA_URL}/api/generate", json=body)
            if r.status_code == 400 and "think" in r.text:  # a model without a thinking switch
                body.pop("think")
                r = await client.post(f"{OLLAMA_URL}/api/generate", json=body)
            r.raise_for_status()
            return r.json().get("response", "").strip() or None
    except (httpx.HTTPError, ValueError):
        return None


def _remember(key: str, value: dict) -> dict:
    _cache[key] = value
    if len(_cache) > 2000:
        _cache.popitem(last=False)
    return value


async def to_english(text: str, context: list[str] | None = None, log: bool = True) -> dict:
    """{'language': 'Polish', 'english': '...', 'skip': bool}. skip is True for English or nothing to translate.
    'resting': True means the model could not be reached. context: the messages sent just before ('Anna: ...').
    TranslateGemma takes no context. log=False keeps it out of the translation log."""
    text = text.strip()[:2000]
    learned = known(text)
    key = "in:" + text + learned + _earlier(context)  # taught something new: ask again
    if key in _cache:
        return _cache[key]
    if READ_MODEL.startswith("translategemma"):
        r = await _gemma_to_english(text)
        if r.get("resting"):
            return r
        if log and not r["skip"]:
            history_log.record("in", r["language"], text, r["english"])
        return _remember(key, r)
    prompt = ("Read this Discord chat message. Say which language it is in, and translate it into natural, everyday "
              "British English the way a friend would say it, keeping jokes, slang and nicknames. Keep Discord "
              "mentions like <@123>, emoji and links exactly as they are. If it is already English, give "
              '"English" as the language. Answer as JSON: {"language": "...", "english": "..."}\n' + prompt_notes()
              + learned + _earlier(context) + "\nMessage: " + text)
    raw = await _ask(prompt, as_json=True)
    if raw is None:
        return {"language": None, "english": None, "skip": True, "resting": True}
    try:
        data = json.loads(raw)
    except ValueError:
        data = {"language": None, "english": raw}
    if not isinstance(data, dict):
        data = {}
    lang = str(data.get("language") or "").strip()
    english = str(data.get("english") or "").strip()
    skip = (not lang or lang.lower().startswith("english") or not english
            or _same(english, text))
    if log and not skip:
        history_log.record("in", lang, text, english)
    return _remember(key, {"language": lang, "english": english, "skip": skip})


async def _gemma_to_english(text: str) -> dict:
    """TranslateGemma only translates, so the language is found first, offline, by lingua."""
    from .detect import detect
    found = hinted_language(text) or detect(text)
    if found is None or found[0] == "English":
        return {"language": found[0] if found else "", "english": "", "skip": True}
    lang, code = found
    prompt = (f"You are a professional {lang} ({code}) to English (en) translator. Your goal is to accurately convey "
              f"the meaning and nuances of the original {lang} text while adhering to English grammar, vocabulary, "
              f"and cultural sensitivities.\nProduce only the English translation, without any additional "
              f"explanations or commentary. Please translate the following {lang} text into English:\n\n\n{text}")
    english = await _ask(prompt, model=READ_MODEL)
    if english is None:
        return {"language": None, "english": None, "skip": True, "resting": True}
    return {"language": lang, "english": english, "skip": not english or _same(english, text)}


async def translate_to(text: str, lang: str, context: list[str] | None = None) -> dict:
    """Any message into the given language (for flag reactions). {'text': ...} or {'resting': True}."""
    text = text.strip()[:2000]
    key = f"to:{lang}:{text}" + _earlier(context)
    if key in _cache:
        return _cache[key]
    out = await _ask(f"Translate this Discord chat message into natural, everyday {lang}, the way a native speaker "
                     "would write it. Keep mentions like <@123>, emoji and links exactly as they are."
                     + prompt_notes(lang) + _earlier(context)
                     + "\nReply with the translation only.\n\nMessage: " + text)
    if not out:
        return {"text": None, "resting": True}
    history_log.record("to", lang, text, out)
    return _remember(key, {"text": out})


def _same(a: str, b: str) -> bool:
    return " ".join(_words(a)) == " ".join(_words(b))


async def from_english(text: str, lang: str, style: str = "casual", context: list[str] | None = None) -> dict:
    """Your English, written the way a native speaker would type it, plus what it says back in English."""
    text = text.strip()[:1500]
    style = style if style in STYLES else "casual"
    key = f"out:{lang}:{style}:{text}" + _earlier(context)
    if key in _cache:
        return _cache[key]
    prompt = (f"You are a native {lang} speaker helping {FRIEND} write on Discord. "
              f"Rewrite their message the way a real {lang} person would actually write it: {STYLES[style]}. "
              "Do not translate word for word. Use natural phrasing and correct grammar. Never add anything they did "
              "not say. Keep their emoji, mentions and links exactly as they are." + prompt_notes(lang)
              + _earlier(context) + "\nReply with the message only.\n\nTheir message: " + text)
    out = await _ask(prompt, model=REPLY_MODEL)
    if not out:
        return {"text": None, "back": None, "resting": True}
    back = await _ask("Translate this message into natural, everyday British English. Reply with the translation "
                      "only.\n\n" + out)
    history_log.record("out", lang, text, out, back)
    return _remember(key, {"text": out, "back": back})


async def suggest(context: list[str], lang: str, style: str = "casual") -> list[dict]:
    """Three replies you might send next: [{'en': ..., 'text': ...}]. Empty when the AI can't be reached."""
    raw = await _ask(f"{FRIEND[0].upper() + FRIEND[1:]} is chatting on Discord with people who speak {lang}. Suggest "
                     "three short replies they might send next, each a different kind (for example: a yes, a question "
                     f"back, a kind word). Style: {STYLES.get(style, STYLES['casual'])}. Write each one in English and "
                     f"as a native {lang} speaker would type it. No emoji unless they used some."
                     + prompt_notes(lang) + "\nThe chat so far, newest last:\n" + "\n".join(context)
                     + '\n\nAnswer as JSON: {"replies": [{"en": "...", "text": "..."}]}', as_json=True, model=REPLY_MODEL)
    try:
        found = json.loads(raw or "{}").get("replies", [])
        return [{"en": str(r["en"]).strip(), "text": str(r["text"]).strip()}
                for r in found if r.get("text") and r.get("en")][:3]
    except (ValueError, AttributeError, TypeError):
        return []


async def summary(context: list[str]) -> str | None:
    return await _ask(f"Here is a Discord chat (it may be in another language). Write {FRIEND} a short, calm catch-up in "
                      "plain British English: two to four bullet points on what was said and anything the others asked or "
                      "are waiting for. Bullet points only, no headings, no bold.\n\n" + "\n".join(context))


async def health() -> dict:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=2.0), verify=TLS) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            models = [m.get("name") for m in r.json().get("models", [])]
        return {"ai": True, "model": MODEL, "read_model": READ_MODEL, "installed": MODEL in models or f"{MODEL}:latest" in models}
    except (httpx.HTTPError, ValueError):
        return {"ai": False, "model": MODEL}
