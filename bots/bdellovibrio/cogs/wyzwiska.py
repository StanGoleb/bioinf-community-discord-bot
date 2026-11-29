"""Wyzwiska: losowe przytyki z listy zarządzanej komendami."""

import random

import discord
from discord.ext import commands

from common.checks import permitted
from common.config import read_yaml


class Wyzwiska(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS insults (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
        if not self.db.one("SELECT 1 FROM insults LIMIT 1"):
            for text in read_yaml(self.bot.config["bot_dir"] / "seed" / "insults.yaml") or []:
                self.db.execute("INSERT INTO insults (text) VALUES (?)", (str(text),))

    def all(self):
        return self.db.all("SELECT id, text FROM insults ORDER BY id")

    @commands.command(help="wyzwij @osoba – wyzywa osobę losowym wyzwiskiem")
    @permitted()
    async def wyzwij(self, ctx, user: discord.User):
        insults = self.all()
        if not insults:
            await ctx.send("Lista wyzwisk jest pusta.")
            return
        await ctx.send(f"{user.mention} {random.choice(insults)['text']}")

    @commands.command(help='nowe_wyzwisko "tekst" – dodaje wyzwisko do listy')
    @permitted()
    async def nowe_wyzwisko(self, ctx, *, text: str):
        cur = self.db.execute("INSERT INTO insults (text) VALUES (?)", (text.strip('"'),))
        await ctx.send(f"Dodano wyzwisko #{cur.lastrowid}: {text}")

    @commands.command(help="lista_wyzwisk – lista wyzwisk z numerami")
    @permitted()
    async def lista_wyzwisk(self, ctx):
        lines = [f"[{row['id']}] {row['text']}" for row in self.all()] or ["(pusto)"]
        for chunk in discord.utils.as_chunks(lines, 40):
            await ctx.send("\n".join(chunk))

    @commands.command(help="usun_wyzwisko <numer> – usuwa wyzwisko o danym numerze (z lista_wyzwisk)")
    @permitted()
    async def usun_wyzwisko(self, ctx, insult_id: int):
        row = self.db.one("SELECT text FROM insults WHERE id = ?", (insult_id,))
        if not row:
            await ctx.send(f"Nie ma wyzwiska #{insult_id}.")
            return
        self.db.execute("DELETE FROM insults WHERE id = ?", (insult_id,))
        await ctx.send(f"Usunięto wyzwisko #{insult_id}: {row['text']}")


async def setup(bot):
    await bot.add_cog(Wyzwiska(bot))
