"""Base class shared by all bots: config, logging, database, cog loading, error handling."""

import logging

import discord
from discord.ext import commands

from common.checks import NoPermission
from common.config import load_config
from common.db import Database

log = logging.getLogger("bot")

ACTIVITY_TYPES = {
    "playing": discord.ActivityType.playing,
    "watching": discord.ActivityType.watching,
    "listening": discord.ActivityType.listening,
}


class BaseBot(commands.Bot):
    def __init__(self, bot_dir):
        self.config = load_config(bot_dir)
        logging.basicConfig(level=self.config.get("log_level", "INFO"),
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")

        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = bool(self.config.get("members_intent", False))

        activity = None
        if act := self.config.get("activity"):
            activity = discord.Activity(type=ACTIVITY_TYPES[act["type"]], name=act["name"])

        super().__init__(command_prefix=self.config["prefix"], intents=intents,
                         activity=activity, help_command=None)
        self.name = self.config["name"]
        self.db = Database(self.config["data_dir"] / "bot.db")

    @property
    def guild(self):
        """The guild this bot instance manages in the current environment."""
        return self.get_guild(self.config["guild_id"])

    def asset(self, name):
        return self.config["bot_dir"] / "assets" / name

    async def setup_hook(self):
        # the same token serves prod and test guilds: answer only in this environment's guild (and DMs)
        self.add_check(lambda ctx: ctx.guild is None or ctx.guild.id == self.config["guild_id"])
        for ext in ["common.cogs.core", *self.config.get("cogs", [])]:
            await self.load_extension(ext)
            log.info("loaded %s", ext)

    async def on_ready(self):
        log.info("logged in as %s (env=%s)", self.user, self.config["env"])

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        if ctx.guild and ctx.guild.id != self.config["guild_id"]:
            return  # other environment's guild: stay silent
        if isinstance(error, NoPermission):
            await ctx.send(str(error))
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("Ta komenda działa tylko na serwerze.")
        elif isinstance(error, (commands.UserInputError, commands.BadArgument)):
            await ctx.send(f"Złe użycie. {ctx.command.help or ''}")
        else:
            log.exception("command %s failed", ctx.command, exc_info=error)
            await ctx.send("Coś poszło nie tak, admin dostał log.")

    def run_bot(self):
        self.run(self.config["token"], log_handler=None)
