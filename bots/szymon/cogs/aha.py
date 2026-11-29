"""Aha: Szymon od czasu do czasu odpowiada „Aha.” na wybranych kanałach."""

import random

from discord.ext import commands

from common.config import read_yaml


class Aha(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = bot.config.section("aha")
        self.replies = read_yaml(bot.asset("ahas.yaml"))

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or message.channel.id not in (self.cfg.get("channels") or []):
            return
        if random.randint(1, self.cfg.get("chance", 33)) == 1:
            await message.reply(random.choice(self.replies), mention_author=False)

    @commands.command(help="aha – Aha.")
    async def aha(self, ctx):
        await ctx.reply(random.choice(self.replies), mention_author=False)


async def setup(bot):
    await bot.add_cog(Aha(bot))
