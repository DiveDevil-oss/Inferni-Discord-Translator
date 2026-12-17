"""Voice subtitles: what people say in Discord voice chat, in English, in a small always-on-top window.

It listens to your PC's own sound output (what you hear in your headphones), so it works in any server,
including ones you can't add a bot to, and needs no bot at all. Nothing is changed in Discord.
Speech is turned into English on this PC by Whisper (idea from discord-translate).

Run it with "Start Voice Subtitles.bat". Other sound on the PC (music, videos) gets subtitled too, so pause it."""
from __future__ import annotations

import logging
import os
import queue
import threading
import time

import numpy as np

log = logging.getLogger("inferni.voice")

RATE = 16000
CHUNK = RATE // 10  # 0.1 s
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")  # tiny, base, small, medium, large-v3 (bigger = better, slower)
VOICE_TRANSLATOR = os.getenv("VOICE_TRANSLATOR", "whisper")  # whisper (fast) or ollama (Whisper hears, Gemma translates)
SHOW_ENGLISH = os.getenv("VOICE_SHOW_ENGLISH", "off").lower() == "on"
NAMES = {"it": "Italian", "pl": "Polish", "de": "German", "sv": "Swedish", "nl": "Dutch", "fr": "French",
         "ro": "Romanian", "es": "Spanish", "pt": "Portuguese", "ru": "Russian", "uk": "Ukrainian", "tr": "Turkish",
         "en": "English", "cs": "Czech", "el": "Greek", "fi": "Finnish", "hu": "Hungarian", "da": "Danish",
         "no": "Norwegian", "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ar": "Arabic"}


class Segmenter:
    """Cuts a stream of 0.1 s sound chunks into spoken sentences, at pauses."""

    def __init__(self, threshold: float = 0.01, pause: float = 0.7, longest: float = 12.0, shortest: float = 0.6):
        self.threshold, self.pause, self.longest, self.shortest = threshold, pause, longest, shortest
        self.buf: list[np.ndarray] = []
        self.pre: list[np.ndarray] = []  # a little sound before speech starts, so first syllables aren't cut
        self.voiced = 0
        self.quiet = 0

    def feed(self, chunk: np.ndarray) -> np.ndarray | None:
        loud = float(np.sqrt(np.mean(chunk ** 2))) > self.threshold
        if not self.buf:
            if loud:
                self.buf = self.pre + [chunk]
                self.voiced, self.quiet = 1, 0
            else:
                self.pre = (self.pre + [chunk])[-3:]
            return None
        self.buf.append(chunk)
        if loud:
            self.voiced += 1
            self.quiet = 0
        else:
            self.quiet += 1
        seconds = len(self.buf) / 10
        if self.quiet / 10 >= self.pause or seconds >= self.longest:
            out, voiced = np.concatenate(self.buf), self.voiced / 10
            self.buf, self.pre, self.voiced, self.quiet = [], [], 0, 0
            return out if voiced >= self.shortest else None
        return None


class Subtitles:
    """Small always-on-top window with the last few lines. Drag it anywhere."""

    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.title("Inferni Voice Subtitles")
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.9)
        except tk.TclError:
            pass
        self.root.configure(bg="#0b0b0b")
        self.root.geometry(f"640x170+{self.root.winfo_screenwidth() // 2 - 320}+{self.root.winfo_screenheight() - 260}")
        self.text = tk.Text(self.root, bg="#0b0b0b", fg="#eeeeee", font=("Segoe UI", 13), wrap="word",
                            borderwidth=0, highlightthickness=0, padx=12, pady=8)
        self.text.tag_configure("lang", foreground="#e8a06c", font=("Segoe UI", 10))
        self.text.pack(fill="both", expand=True)
        self.q: queue.Queue = queue.Queue()
        self.say("Listening… speech in other languages appears here in English.", "")
        self.root.after(100, self._poll)

    def say(self, english: str, lang: str):
        self.q.put((english, lang))

    def _poll(self):
        try:
            while True:
                english, lang = self.q.get_nowait()
                self.text.configure(state="normal")
                if lang:
                    self.text.insert("end", lang + "  ", "lang")
                self.text.insert("end", english + "\n")
                lines = int(self.text.index("end-1c").split(".")[0])
                if lines > 30:
                    self.text.delete("1.0", f"{lines - 30}.0")
                self.text.see("end")
                self.text.configure(state="disabled")
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def run(self):
        self.root.mainloop()


def load_whisper():
    from faster_whisper import WhisperModel
    try:
        return WhisperModel(WHISPER_MODEL, device="auto", compute_type="default")
    except Exception as e:  # no working GPU libraries: the CPU is slower but fine for small models
        log.info("GPU not usable for Whisper (%s), using the CPU", e)
        return WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")


def listen(segments: queue.Queue, stop: threading.Event):
    """Records what the PC plays (loopback of the default speakers/headphones)."""
    import soundcard as sc
    seg = Segmenter()
    while not stop.is_set():
        speaker = sc.default_speaker()
        mic = sc.get_microphone(id=str(speaker.name), include_loopback=True)
        log.info("Listening to: %s", speaker.name)
        with mic.recorder(samplerate=RATE, channels=1, blocksize=CHUNK) as rec:
            started = time.monotonic()
            while not stop.is_set() and time.monotonic() - started < 60:  # re-check the output device each minute
                data = rec.record(numframes=CHUNK)
                out = seg.feed(data.reshape(-1).astype(np.float32))
                if out is not None:
                    segments.put(out)


def translate_loop(segments: queue.Queue, subs: Subtitles, stop: threading.Event):
    import asyncio
    model = load_whisper()
    subs.say(f"Ready (Whisper {WHISPER_MODEL}).", "")
    task = "transcribe" if VOICE_TRANSLATOR == "ollama" else "translate"
    while not stop.is_set():
        audio = segments.get()
        if segments.qsize() > 5:  # falling behind: drop old speech rather than lag minutes behind
            continue
        parts, info = model.transcribe(audio, task=task, vad_filter=True, beam_size=1,
                                       condition_on_previous_text=False)
        text = " ".join(p.text.strip() for p in parts).strip()
        if not text:
            continue
        lang = NAMES.get(info.language, info.language)
        if info.language == "en":
            if SHOW_ENGLISH:
                subs.say(text, "English")
            continue
        if task == "transcribe":
            from . import translate as t
            r = asyncio.run(t.to_english(text, log=False))  # speech is not kept
            text = r.get("english") or text
        subs.say(text, lang)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    subs = Subtitles()
    segments: queue.Queue = queue.Queue()
    stop = threading.Event()
    threading.Thread(target=listen, args=(segments, stop), daemon=True).start()
    threading.Thread(target=translate_loop, args=(segments, subs, stop), daemon=True).start()
    try:
        subs.run()
    finally:
        stop.set()


if __name__ == "__main__":
    main()
