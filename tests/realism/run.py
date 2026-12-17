"""Realism test: real-looking Discord chats go through the real bot code and your real local AI.
No Discord, no token, nothing leaves this PC. Start with "Start Realism Test.bat", or:

    .venv\\Scripts\\python.exe -m tests.realism.run            all chats
    ... --only polish        chats with this word in the name
    ... --no-context         without the earlier messages, to see what they add
    ... --open               show the report page at the end

Add your own chats to chats.json. For each message: "lang" and "has" (one word from every group must be in the
English), "not" (words that mean it got it wrong), "silent" (the bot must not answer) or "quiet_ok" (either is fine)."""
from __future__ import annotations

import argparse
import asyncio
import html
import json
import re
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

from bot import history_log, translate as t
from bot.detect import detect
from tests.realism.fake_discord import Server

HERE = Path(__file__).resolve().parent
REPORT = HERE / "report.html"
history_log.FILE = None  # pretend chats do not belong in the real log


class AiGone(Exception):
    pass


REST = 1.0  # seconds between messages, so the graphics card gets a breather


def has(text: str, word: str) -> bool:
    """Word starts count ('follow' finds 'following'), but 'ten' is not in 'often'."""
    start = r"(?<!\w)" if word[0].isalnum() else ""
    return re.search(start + re.escape(word), text, re.IGNORECASE) is not None


def judge(want: dict, card: str | None) -> list[str]:
    """What is wrong with this card. Empty = good."""
    if want.get("quiet_ok"):
        return []
    if want.get("silent"):
        return [f"should stay silent, but said: {card}"] if card else []
    if not card:
        return ["no translation"]
    head, _, english = card.partition("\n")
    wrong = []
    if want.get("lang") and want["lang"] not in head:
        wrong.append(f"language should be {want['lang']}")
    wrong += ["missing: " + " / ".join(group) for group in want.get("has", []) if not any(has(english, w) for w in group)]
    wrong += [f"wrong word: {w}" for w in want.get("not", []) if has(english, w)]
    return wrong


async def play(chat: dict, folder: Path, context: bool) -> list[dict]:
    server = Server(folder)
    if not context:
        server.bot.history.before = lambda *_: []
    rows = []
    for m in chat["messages"]:
        began = time.perf_counter()
        msg = await server.say(m["who"], m["say"], m.get("after", 20))
        took = time.perf_counter() - began
        if server.bot.waiting:  # no answer: don't keep asking, something is wrong
            raise AiGone
        rows.append({"want": m, "msg": msg, "took": took, "flags": []})
        for flag, lang in m.get("flags", {}).items():
            await server.react("Reader", msg, flag)
            answer = (server.answers(msg) or [""])[-1].partition("\n")[2]
            found = detect(answer) if answer else None
            rows[-1]["flags"].append((flag, answer, [] if found and found[0] == lang else [f"{flag} should be {lang}"]))
            await asyncio.sleep(REST)
        if took > 0.1:  # the AI was asked
            await asyncio.sleep(REST)
    for r in rows:  # judged at the end: quick messages share one card, which grows
        r["card"] = server.card(r["msg"])
        r["wrong"] = judge(r["want"], r["card"]) + [w for _, _, bad in r["flags"] for w in bad]
    return rows


def report(results: list[tuple[str, list[dict]]], line: str) -> str:
    e = html.escape
    out = []
    for name, rows in results:
        out.append(f"<section><h2>{e(name)}</h2>")
        for r in rows:
            card = r["card"] or ("<i>silent</i>" if not r["flags"] else "")
            shown = card if card.startswith("<i>") else e(card.removeprefix("-# ")).replace("\n", "<br>")
            flags = "".join(f"<div class=card>{e(f)} {e(a)}</div>" for f, a, _ in r["flags"])
            state = "bad" if r["wrong"] else "ok"
            out.append(f"<article class={state}><b>{e(r['want']['who'])}</b> <small>{r['took']:.1f}s</small>"
                       f"<p>{e(r['want']['say'])}</p>" + (f"<div class=card>{shown}</div>" if shown else "") + flags
                       + "".join(f"<div class=why>✗ {e(w)}</div>" for w in r["wrong"]) + "</article>")
        out.append("</section>")
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Translator realism test</title><style>
body{{margin:0;padding:20px 28px;background:#1e1f22;color:#dbdee1;font:16px/1.45 "Segoe UI",sans-serif}}
h1{{margin:0 0 4px;font-size:24px}}h2{{margin:0 0 8px;font-size:17px}}p{{margin:2px 0 6px}}small,i{{color:#949ba4}}
main{{display:grid;gap:16px;margin-top:16px;grid-template-columns:repeat(auto-fill,minmax(min(100%,400px),1fr));align-items:start}}
section{{background:#313338;border-radius:10px;padding:14px 16px}}article{{border-left:4px solid #23a55a;padding:2px 0 2px 12px;margin:0 0 12px;overflow-wrap:anywhere}}
article.bad{{border-color:#f23f43}}.card{{background:#2b2d31;border-radius:6px;padding:6px 10px;margin-top:4px}}.why{{color:#ff8a8c;margin-top:4px}}
</style><h1>Translator realism test</h1><div>{e(line)}</div><main>{''.join(out)}</main></html>"""


async def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("--only", default="")
    ask.add_argument("--no-context", action="store_true")
    ask.add_argument("--open", action="store_true")
    opts = ask.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    health = await t.health()
    if not health["ai"]:
        print("The local AI isn't answering. Start Ollama, then run this again.")
        return 2
    chats = [c for c in json.loads((HERE / "chats.json").read_text("utf-8")) if opts.only.lower() in c["chat"].lower()]
    if not chats:
        print("No chat has that word in its name.")
        return 2
    print(f"Waking {t.READ_MODEL}...", flush=True)
    if await t._ask("Say hello.", model=t.READ_MODEL) is None:
        print(f"{t.READ_MODEL} doesn't answer. Is it installed? (ollama pull {t.READ_MODEL})")
        return 2

    results = []
    with tempfile.TemporaryDirectory() as folder:
        for chat in chats:
            print(f"\n{chat['chat']}", flush=True)
            try:
                rows = await play(chat, Path(folder), not opts.no_context)
            except AiGone:
                print("The local AI stopped answering. Stopped here. Check Ollama and the graphics card.")
                return 2
            results.append((chat["chat"], rows))
            for r in rows:
                said = (r["card"] or "(silent)").partition("\n")[2] or "(silent)"
                print(f"  {'FAIL' if r['wrong'] else 'ok  '} {r['want']['say']}  ->  {said.replace(chr(10), ' | ')}")
                for w in r["wrong"]:
                    print(f"         {w}")
    every = [r for _, rows in results for r in rows]
    good = sum(not r["wrong"] for r in every)
    asked = [r["took"] for r in every if r["took"] > 0.1] or [0]
    line = (f"{good} of {len(every)} messages good. {sum(asked) / len(asked):.1f}s per translation, slowest "
            f"{max(asked):.1f}s. Model: {t.READ_MODEL}{', without earlier messages' if opts.no_context else ''}.")
    print("\n" + line)
    REPORT.write_text(report(results, line), "utf-8")
    print(f"Report: {REPORT}")
    if opts.open:
        webbrowser.open(REPORT.as_uri())
    return 0 if good == len(every) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
