"""Commands every bot has: help, ping, kanaly, czatuj."""

from discord.ext import commands

from common.checks import is_permitted, permitted


class Core(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def channels(self):
        """Channels this bot may post to with `czatuj`: config `channels: {name: id}`."""
        return self.bot.config.get("channels") or {}

    @commands.command(help="help [komenda] – lista komend albo opis jednej")
    async def help(self, ctx, command_name: str = None):
        if command_name:
            command = self.bot.get_command(command_name)
            if not command or not is_permitted(self.bot, ctx.author, command.qualified_name):
                await ctx.send(f"Nie znam komendy `{command_name}`.")
                return
            await ctx.send(command.help or "Brak opisu.")
            return
        lines = [f"Komendy {self.bot.name} dostępne dla Ciebie (prefiks `{self.bot.command_prefix}`):"]
        for command in sorted(self.bot.commands, key=lambda c: c.name):
            if not command.hidden and is_permitted(self.bot, ctx.author, command.qualified_name):
                lines.append(f"`{command.name}` – {command.help or 'brak opisu'}")
        await ctx.send("\n".join(lines))

    @commands.command(help="ping – sprawdza, czy bot żyje")
    async def ping(self, ctx):
        await ctx.send(f"Pong! {round(self.bot.latency * 1000)} ms")

    @commands.command(help="kanaly – kanały, na które bot może pisać")
    async def kanaly(self, ctx):
        await ctx.send("Kanały: " + (", ".join(self.channels()) or "brak"))

    @commands.command(help='czatuj "wiadomość" [kanał] – bot pisze na wskazany kanał')
    @permitted()
    async def czatuj(self, ctx, message: str, channel_name: str = "test"):
        channel_id = self.channels().get(channel_name)
        if not channel_id:
            await ctx.send(f"Nie znam kanału `{channel_name}`. Użyj `{self.bot.command_prefix}kanaly`.")
            return
        await self.bot.get_channel(channel_id).send(message)


async def setup(bot):
    await bot.add_cog(Core(bot))
