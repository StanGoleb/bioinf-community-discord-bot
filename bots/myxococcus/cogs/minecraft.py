"""Minecraft: server status in channel names, who is playing, chat bridge. Talks to the server through Crafty."""

import logging
import os
import time

import discord
from discord.ext import commands, tasks

from bots.myxococcus import crafty as c

log = logging.getLogger("minecraft")


class Minecraft(commands.Cog):
    def __init__(self, bot, crafty=None):
        self.bot = bot
        self.cfg = bot.config.section("minecraft")
        self.crafty = crafty or c.Crafty(self.cfg["crafty_url"], self.cfg["server_id"], os.getenv("CRAFTY_TOKEN"))
        self.fresh = c.Freshness()
        self.state = None        # {"online": bool, "count", "max", "players"}; None = not known yet
        self.sky = None          # icons for the category name
        self.sky_asked = None    # when; None = not since the server started
        self.renamed = {}        # channel id -> time of the last rename
        self.log_lines = None    # None = first poll, skip history
        self.failing = set()

    async def cog_load(self):
        await self.crafty.open()
        for loop in (self.poll_stats, self.rename_channels, self.poll_chat):
            loop.start()

    async def cog_unload(self):
        for loop in (self.poll_stats, self.rename_channels, self.poll_chat):
            loop.cancel()
        await self.crafty.close()

    def report(self, what, error=None):
        """Log a failure once, not on every poll."""
        if error and what not in self.failing:
            self.failing.add(what)
            log.warning("%s: %s", what, error)
        elif not error and what in self.failing:
            self.failing.discard(what)
            log.info("%s: znowu działa", what)

    # ---------- status ----------

    @tasks.loop(seconds=20)
    async def poll_stats(self):
        try:
            stats = await self.crafty.stats()
        except c.CraftyError as e:
            self.report("stats", e)
            self.state = None    # Crafty itself is unreachable: keep the old names rather than guess
            return
        self.report("stats")
        online = self.fresh.online(stats)
        if online is None:
            return
        self.state = {"online": online, "count": int(stats.get("online") or 0) if online else 0,
                      "max": int(stats.get("max") or 0) if online else 0,
                      "players": c.player_names(stats.get("players")) if online else []}

    def wanted_names(self):
        s, names = self.state, self.cfg["names"]
        wanted = {self.cfg.get("status_channel"): names["status"].format(status="Online ⚡" if s["online"] else "Offline ❄"),
                  self.cfg.get("players_channel"): names["players"].format(online=s["count"], max=s["max"])}
        if self.cfg.get("category") and (self.sky or not s["online"]):
            wanted[self.cfg["category"]] = names["category"].format(sky=self.sky or "").strip()
        return wanted

    async def update_sky(self):
        """Ask for time and weather once after a start, then only while somebody plays: each question lands in the log."""
        if not self.state["online"]:
            self.sky = self.sky_asked = None
            return
        now = time.monotonic()
        if self.sky_asked is not None and (not self.state["count"] or now - self.sky_asked < self.cfg["rename_every"]):
            return
        try:
            answer = await self.crafty.sky()
        except c.CraftyError as e:
            self.report("sky", e)
            return
        if answer:    # no answer = still starting, ask again on the next pass
            self.report("sky")
            self.sky_asked, self.sky = now, c.sky_icons(*answer)

    @tasks.loop(seconds=20)
    async def rename_channels(self):
        if not self.state:
            return
        if self.cfg.get("category"):
            await self.update_sky()
        if not self.state:
            return
        for channel_id, name in self.wanted_names().items():
            channel = channel_id and self.bot.get_channel(channel_id)
            if not channel or channel.name == name:
                continue
            now = time.monotonic()
            if now - self.renamed.get(channel_id, -1e9) < self.cfg["rename_every"]:
                continue
            self.renamed[channel_id] = now
            try:
                await channel.edit(name=name, reason="status serwera Minecraft")
                self.report("rename")
            except discord.HTTPException as e:
                self.report("rename", e)

    @commands.command(help="gracze – kto teraz gra na serwerze Minecraft")
    async def gracze(self, ctx):
        s = self.state
        if s is None:
            text = "Nie wiem, nie mam teraz połączenia z serwerem. Spróbuj za chwilę."
        elif not s["online"]:
            text = "Serwer jest wyłączony ❄"
        elif not s["count"]:
            text = "Serwer działa ⚡, ale nikt nie gra."
        else:
            text = f"Gra {s['count']}/{s['max']}"
            if s["players"]:
                text += ": " + ", ".join(discord.utils.escape_markdown(p) for p in s["players"])
        await ctx.send(text, allowed_mentions=discord.AllowedMentions.none())

    # ---------- chat ----------

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or message.channel.id != self.cfg.get("chat_channel"):
            return
        if message.content.startswith(self.bot.command_prefix):
            return
        text = " ".join(message.clean_content.split())
        if message.attachments:
            text = f"{text} [załącznik]".strip()
        if not text:
            return
        try:
            await self.crafty.command(c.tellraw(message.author.display_name, text))
            self.report("tellraw")
        except c.CraftyError as e:
            self.report("tellraw", e)
            try:
                await message.add_reaction("💤")    # did not reach the game
            except discord.HTTPException:
                pass

    @tasks.loop(seconds=3)
    async def poll_chat(self):
        channel = self.bot.get_channel(self.cfg.get("chat_channel") or 0)
        if not channel:
            return
        try:
            lines = await self.crafty.log()
        except c.CraftyError as e:
            self.report("logs", e)
            return
        self.report("logs")
        added = [] if self.log_lines is None else c.new_lines(self.log_lines, lines)
        self.log_lines = lines
        chat = [f"**{discord.utils.escape_markdown(who)}**: {text}" for who, text in filter(None, map(c.parse_chat, added))]
        if not chat:
            return
        try:
            # one message per poll keeps a busy chat within Discord's limits
            await channel.send("\n".join(chat)[:2000], allowed_mentions=discord.AllowedMentions.none())
            self.report("send")
        except discord.HTTPException as e:
            self.report("send", e)

    @poll_stats.before_loop
    @rename_channels.before_loop
    @poll_chat.before_loop
    async def wait_ready(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Minecraft(bot))
