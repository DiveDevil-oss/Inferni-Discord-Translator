"""Inferni Discord Translator: a Discord bot that shows non-English messages in English, using your local AI."""
from __future__ import annotations

import asyncio
import logging
import os

import discord
from discord import app_commands

from . import translate as t
from .bursts import Bursts
from .channels import Channels

log = logging.getLogger("inferni")
NO_PINGS = discord.AllowedMentions.none()
FLAGS = {"polish": "🇵🇱", "german": "🇩🇪", "swedish": "🇸🇪", "dutch": "🇳🇱", "flemish": "🇧🇪", "belgian french": "🇧🇪",
         "french": "🇫🇷", "romanian": "🇷🇴", "spanish": "🇪🇸", "italian": "🇮🇹", "portuguese": "🇵🇹",
         "russian": "🇷🇺", "ukrainian": "🇺🇦", "turkish": "🇹🇷", "japanese": "🇯🇵", "chinese": "🇨🇳",
         "korean": "🇰🇷", "arabic": "🇸🇦", "hindi": "🇮🇳", "norwegian": "🇳🇴", "danish": "🇩🇰", "finnish": "🇫🇮"}


def card(language: str, english: str) -> str:
    flag = FLAGS.get(language.lower(), "🌐")
    return f"-# {flag} {language} → English\n{english}"[:2000]


class Bot(discord.Client):
    def __init__(self, channels: Channels):
        intents = discord.Intents.default()
        intents.message_content = True  # needed to read messages; switch it on in the Developer Portal too
        super().__init__(intents=intents, allowed_mentions=NO_PINGS)
        self.tree = app_commands.CommandTree(self)
        self.channels = channels
        self.busy = asyncio.Semaphore(2)  # don't flood the local AI
        self.bursts = Bursts()
        self.flagged: set[tuple[int, str]] = set()

    async def setup_hook(self):
        register(self)
        await self.tree.sync()

    async def on_ready(self):
        h = await t.health()
        state = f"AI ready ({h['model']})" if h["ai"] else "AI NOT reachable: start Ollama"
        log.info("Logged in as %s in %d server(s). %s", self.user, len(self.guilds), state)

    # ------------------------------------------------------------ automatic translation, one card per burst
    def _wanted(self, msg: discord.Message) -> bool:
        if msg.author.bot or not msg.guild or not msg.content:
            return False
        channel_id = getattr(msg.channel, "parent_id", None) or msg.channel.id  # threads follow their channel
        return self.channels.active(channel_id) and self.channels.active(msg.channel.id)

    async def on_message(self, msg: discord.Message):
        if not self._wanted(msg) or not t.worth_checking(msg.content):
            return
        burst = self.bursts.add(msg.channel.id, msg.author.id, msg.id, msg.content)
        await self.refresh(burst)

    async def refresh(self, burst):
        """Translate everything in the burst and post or update its one card."""
        async with burst.lock:
            text = burst.text()
            if text:
                async with self.busy:
                    r = await t.to_english(text)
                if r.get("resting"):
                    log.warning("Local AI not reachable, message skipped")
                    return
            channel = self.get_channel(burst.channel_id)
            if channel is None:
                return
            try:
                if not text or r["skip"]:
                    if burst.card_id:
                        await channel.get_partial_message(burst.card_id).delete()
                        self.bursts.set_card(burst, None)
                    return
                body = card(r["language"], r["english"])
                if burst.card_id:
                    await channel.get_partial_message(burst.card_id).edit(content=body)
                else:
                    sent = await channel.get_partial_message(burst.first_id).reply(
                        body, mention_author=False, silent=True)
                    self.bursts.set_card(burst, sent.id)
            except discord.NotFound:  # the card or the message was deleted meanwhile
                self.bursts.set_card(burst, None)
            except discord.HTTPException as e:
                log.warning("Could not post translation: %s", e)

    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        msg = payload.message
        if msg.author.bot or "content" not in payload.data:
            return
        burst = self.bursts.edit(msg.id, msg.content)
        if burst:
            await self.refresh(burst)
        elif self._wanted(msg) and t.worth_checking(msg.content):  # was English, now isn't
            await self.on_message(msg)

    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        self.bursts.card_gone(payload.message_id)
        burst = self.bursts.remove(payload.message_id)
        if burst:
            await self.refresh(burst)

    # ------------------------------------------------------------ flag reactions: 🇮🇹 translates into Italian
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        lang = FLAG_LANGS.get(str(payload.emoji))
        if not lang or not payload.guild_id or (self.user and payload.user_id == self.user.id):
            return
        if (payload.message_id, lang) in self.flagged:
            return
        channel = self.get_channel(payload.channel_id)
        if channel is None:
            return
        try:
            msg = await channel.fetch_message(payload.message_id)
        except discord.HTTPException:
            return
        if not msg.content or msg.author == self.user:
            return
        if len(self.flagged) > 5000:
            self.flagged.clear()
        self.flagged.add((payload.message_id, lang))
        async with self.busy:
            if lang == "English":
                r = await t.to_english(msg.content)
                out = None if r.get("resting") else (r["english"] or msg.content)
            else:
                out = (await t.translate_to(msg.content, lang)).get("text")
        if not out:
            self.flagged.discard((payload.message_id, lang))
            return
        flag = str(payload.emoji)
        try:
            await msg.reply(f"-# {flag} → {lang}, asked by <@{payload.user_id}>\n{out}"[:2000],
                            mention_author=False, silent=True)
        except discord.HTTPException as e:
            log.warning("Could not post flag translation: %s", e)


FLAG_LANGS = {"🇮🇹": "Italian", "🇵🇱": "Polish", "🇩🇪": "German", "🇦🇹": "German", "🇸🇪": "Swedish", "🇳🇱": "Dutch",
              "🇧🇪": "Flemish", "🇫🇷": "French", "🇷🇴": "Romanian", "🇪🇸": "Spanish", "🇵🇹": "Portuguese",
              "🇧🇷": "Portuguese", "🇬🇧": "English", "🇺🇸": "English", "🇺🇦": "Ukrainian", "🇷🇺": "Russian",
              "🇹🇷": "Turkish", "🇯🇵": "Japanese", "🇰🇷": "Korean", "🇨🇳": "Chinese", "🇬🇷": "Greek",
              "🇨🇿": "Czech", "🇳🇴": "Norwegian", "🇩🇰": "Danish", "🇫🇮": "Finnish", "🇭🇺": "Hungarian"}


def register(bot: Bot):
    tree = bot.tree
    installs = app_commands.allowed_installs(guilds=True, users=True)
    everywhere = app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)

    @tree.context_menu(name="Translate to English")
    @installs
    @everywhere
    async def translate_message(inter: discord.Interaction, message: discord.Message):
        if not message.content:
            await inter.response.send_message("That message has no text.", ephemeral=True)
            return
        await inter.response.defer(ephemeral=True, thinking=True)
        r = await t.to_english(message.content)
        if r.get("resting"):
            text = "The local AI isn't answering. Is Ollama running on your PC?"
        elif not r["english"] or (r["language"] or "").lower().startswith("english"):
            text = "That message is already in English."
        else:
            text = card(r["language"], r["english"])
        await inter.followup.send(text, ephemeral=True)

    @tree.command(name="say", description="Write your English the way a native speaker would. Only you see it.")
    @app_commands.describe(text="What you want to say, in English", language="Language to write it in",
                           style="Casual for friends, polite for people you don't know well")
    @app_commands.choices(language=[app_commands.Choice(name=l, value=l) for l in t.LANGUAGES],
                          style=[app_commands.Choice(name=s.title(), value=s) for s in t.STYLES])
    @installs
    @everywhere
    async def say(inter: discord.Interaction, text: app_commands.Range[str, 1, 1500], language: str,
                  style: str = "casual"):
        await inter.response.defer(ephemeral=True, thinking=True)
        r = await t.from_english(text, language, style)
        if r.get("resting"):
            await inter.followup.send("The local AI isn't answering. Is Ollama running on your PC?", ephemeral=True)
            return
        body = f"{r['text']}\n-# Means: {r['back'] or '?'}\n-# Copy it and paste it into the chat."
        await inter.followup.send(body[:2000], ephemeral=True)

    @tree.command(name="translator", description="Switch automatic translation on or off in this channel")
    @app_commands.describe(mode="on, off, or status")
    @app_commands.choices(mode=[app_commands.Choice(name=m, value=m) for m in ("on", "off", "status")])
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    async def translator(inter: discord.Interaction, mode: str):
        cid = inter.channel_id
        if mode != "status":
            bot.channels.set(cid, mode == "on")
        state = "on" if bot.channels.active(cid) else "off"
        await inter.response.send_message(f"Automatic translation is **{state}** in this channel.", ephemeral=True)


async def run():
    from . import web
    if os.getenv("HOTKEYS", "on").strip().lower() != "off":
        from . import replies
        replies.start()
    await web.start()
    log.info("Chrome extension link on http://localhost:%d", web.PORT)
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "paste-your-bot-token-here":
        log.info("No bot token in .env, so the bot is off (hotkeys and extension still work). Close this window to stop.")
        await asyncio.Event().wait()
    everywhere = os.getenv("AUTO_TRANSLATE", "all").strip().lower() != "chosen"
    async with Bot(Channels(t.ROOT / "data" / "channels.json", everywhere)) as bot:
        await bot.start(token)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
