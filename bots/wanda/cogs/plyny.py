"""Płyny: losowe piwo z listy zarządzanej komendami."""

import random

import discord
from discord.ext import commands

from common.checks import permitted
from common.config import read_yaml


class Plyny(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS drinks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
        if not self.db.one("SELECT 1 FROM drinks LIMIT 1"):
            for text in read_yaml(self.bot.config["bot_dir"] / "seed" / "plyny.yaml") or []:
                self.db.execute("INSERT INTO drinks (text) VALUES (?)", (str(text),))

    def all(self):
        return self.db.all("SELECT id, text FROM drinks ORDER BY id")

    @commands.command(help="plyny – losowy płyn na dziś")
    async def plyny(self, ctx):
        drinks = self.all()
        await ctx.send(random.choice(drinks)["text"] if drinks else "Lista płynów jest pusta.")

    @commands.command(help='dodaj_plyn "nazwa :emoji:" – dodaje płyn do listy')
    @permitted()
    async def dodaj_plyn(self, ctx, *, text: str):
        cur = self.db.execute("INSERT INTO drinks (text) VALUES (?)", (text.strip('"'),))
        await ctx.send(f"Dodano płyn #{cur.lastrowid}: {text}")

    @commands.command(help="lista_plynow – lista płynów z numerami")
    async def lista_plynow(self, ctx):
        lines = [f"[{row['id']}] {row['text']}" for row in self.all()] or ["(pusto)"]
        for chunk in discord.utils.as_chunks(lines, 40):
            await ctx.send("\n".join(chunk))

    @commands.command(help="usun_plyn <numer> – usuwa płyn o danym numerze (z lista_plynow)")
    @permitted()
    async def usun_plyn(self, ctx, drink_id: int):
        row = self.db.one("SELECT text FROM drinks WHERE id = ?", (drink_id,))
        if not row:
            await ctx.send(f"Nie ma płynu #{drink_id}.")
            return
        self.db.execute("DELETE FROM drinks WHERE id = ?", (drink_id,))
        await ctx.send(f"Usunięto płyn #{drink_id}: {row['text']}")


async def setup(bot):
    await bot.add_cog(Plyny(bot))
