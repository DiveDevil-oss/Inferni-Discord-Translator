"""A tiny local web server for the Chrome extension (Discord in the browser). Only listens on this PC."""
from __future__ import annotations

import os

from aiohttp import web

from . import translate as t
from .context import LINE, MESSAGES

PORT = int(os.getenv("TRANSLATOR_PORT", "8779"))


async def _health(_req):
    return web.json_response(await t.health())


async def _incoming(req: web.Request):
    try:
        body = await req.json()
        text = str(body.get("text", ""))[:4000]
        earlier = body.get("context")
        context = [str(c)[:LINE] for c in earlier if c][-MESSAGES:] if isinstance(earlier, list) else []
    except Exception:
        raise web.HTTPBadRequest()
    if not t.worth_checking(text):
        return web.json_response({"language": "English", "english": None, "skip": True})
    return web.json_response(await t.to_english(text, context))


def make_app() -> web.Application:
    app = web.Application(client_max_size=64 * 1024)
    app.router.add_get("/health", _health)
    app.router.add_post("/incoming", _incoming)
    return app


async def start() -> web.AppRunner:
    runner = web.AppRunner(make_app(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    return runner
