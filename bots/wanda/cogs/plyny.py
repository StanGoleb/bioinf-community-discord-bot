"""Płyny: losowy płyn z listy zarządzanej komendami. Stary żart: komendy działają, ale nie ma ich w `help`."""

import random

import discord
from discord.ext import commands

from common.checks import permitted
from common.config import read_yaml

SEED_VERSION = 2
SHORTCODES = {":triumph:": "😤", ":heart_eyes:": "😍", ":crown:": "👑", ":dizzy_face:": "😵", ":goat:": "🐐", ":rage:": "😡",
              ":confounded:": "😖", ":person_gesturing_no:": "🙅", ":bison:": "🦬", ":cold_face:": "🥶"}


class Plyny(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS drinks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
        if int(self.db.get_setting("drinks_seed", 0)) < SEED_VERSION:
            self.import_seed()
            self.db.set_setting("drinks_seed", SEED_VERSION)

    def import_seed(self):
        """Adds what is missing from the seed list; the first version used shortcodes, which bots cannot send."""
        for row in self.all():
            text = row["text"]
            for code, emoji in SHORTCODES.items():
                text = text.replace(code, emoji)
            if text != row["text"]:
                self.db.execute("UPDATE drinks SET text = ? WHERE id = ?", (text, row["id"]))
        known = {row["text"].casefold() for row in self.all()}
        for text in read_yaml(self.bot.config["bot_dir"] / "seed" / "plyny.yaml") or []:
            if text.casefold() not in known:
                self.db.execute("INSERT INTO drinks (text) VALUES (?)", (text,))

    def all(self):
        return self.db.all("SELECT id, text FROM drinks ORDER BY id")

    @commands.command(hidden=True, help="plyny – losowy płyn na dziś")
    async def plyny(self, ctx):
        drinks = self.all()
        await ctx.send(random.choice(drinks)["text"] if drinks else "Lista płynów jest pusta.")

    @commands.command(hidden=True, help='dodaj_plyn "nazwa :emoji:" – dodaje płyn do listy')
    @permitted()
    async def dodaj_plyn(self, ctx, *, text: str):
        cur = self.db.execute("INSERT INTO drinks (text) VALUES (?)", (text.strip('"'),))
        await ctx.send(f"Dodano płyn #{cur.lastrowid}: {text}")

    @commands.command(hidden=True, help="lista_plynow – lista płynów z numerami")
    async def lista_plynow(self, ctx):
        lines = [f"[{row['id']}] {row['text']}" for row in self.all()] or ["(pusto)"]
        for chunk in discord.utils.as_chunks(lines, 40):
            await ctx.send("\n".join(chunk))

    @commands.command(hidden=True, help="usun_plyn <numer> – usuwa płyn o danym numerze (z lista_plynow)")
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
