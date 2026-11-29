import random

from discord.ext import commands

from common.config import read_yaml


class Wers(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.songs = read_yaml(bot.asset("wers.yaml"))
        self.greetings = read_yaml(bot.asset("przywitania.yaml"))

    @commands.command(help="wers – losowy wers piosenki")
    async def wers(self, ctx):
        song = random.choice(list(self.songs))
        await ctx.send(f"{random.choice(self.greetings)}\n{random.choice(self.songs[song])}\n{song}")


async def setup(bot):
    await bot.add_cog(Wers(bot))
