import discord
from discord.ext import commands


class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(help="fade – fade fade fade")
    @commands.guild_only()
    async def fade(self, ctx):
        await ctx.send(file=discord.File(self.bot.asset("fade.jpg")))


async def setup(bot):
    await bot.add_cog(Fun(bot))
