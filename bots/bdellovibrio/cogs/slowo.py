"""Słowo na dzień: archiwum sentencji, jedna na dzień."""

import re
from datetime import date, timedelta

from discord.ext import commands

from common.checks import permitted
from common.config import read_yaml

DATE_FMT = "%d.%m.%y"


def parse_day(text, today=None):
    """'0', '-1', '+2' (offset in days), 'dd.mm', 'dd.mm.yy' or 'dd.mm.yyyy' -> date, else None.

    A bare 'dd.mm' that would land in the future means last year's date.
    """
    today = today or date.today()
    text = text.strip()
    if re.fullmatch(r"[-+]?\d+", text):
        return today + timedelta(days=int(text))
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2}|\d{4}))?", text)
    if not m:
        return None
    day, month, year = int(m[1]), int(m[2]), m[3]
    try:
        if year:
            return date(int(year) + (2000 if len(year) == 2 else 0), month, day)
        guess = date(today.year, month, day)
        return guess if guess <= today else date(today.year - 1, month, day)
    except ValueError:
        return None


class Slowo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS dictums (day TEXT PRIMARY KEY, text TEXT NOT NULL)")
        if not self.db.one("SELECT 1 FROM dictums LIMIT 1"):
            seed = read_yaml(self.bot.config["bot_dir"] / "seed" / "dictums.yaml") or {}
            for key, text in seed.items():
                day = parse_day(str(key))
                if day:
                    self.db.execute("INSERT OR REPLACE INTO dictums VALUES (?, ?)", (day.isoformat(), str(text)))

    def get(self, day):
        row = self.db.one("SELECT text FROM dictums WHERE day = ?", (day.isoformat(),))
        return row["text"] if row else None

    @commands.command(help="slowo [dzień] – słowo na dzień. Dzień: 0 (dziś), -1 (wczoraj), dd.mm lub dd.mm.yy")
    async def slowo(self, ctx, day_text: str = "0"):
        day = parse_day(day_text)
        if not day:
            await ctx.send(f"Nie rozumiem daty `{day_text}`. {self.slowo.help}")
            return
        text, label = self.get(day), day.strftime(DATE_FMT)
        if day == date.today():
            if text:
                await ctx.send(f"Słowo na dzień {label}: {text}")
            else:
                yesterday = self.get(day - timedelta(days=1)) or "brak słowa z wczoraj?! :o"
                await ctx.send(f"Słowo na dzień {label} już wkrótce!\nSłowo z wczoraj: {yesterday}")
        elif text:
            await ctx.send(f"Archiwalne słowo na dzień {label}: {text}")
        else:
            first, last = self.db.one("SELECT min(day), max(day) FROM dictums")
            span = f" Archiwum: {date.fromisoformat(first):{DATE_FMT}} – {date.fromisoformat(last):{DATE_FMT}}." if first else ""
            await ctx.send(f"Brak słowa na dzień {label} :(" + span)

    @commands.command(help='nowe "słowo" [dzień] – zapisuje słowo na dzień (domyślnie dziś)')
    @permitted()
    async def nowe(self, ctx, text: str, day_text: str = "0"):
        day = parse_day(day_text)
        if not day:
            await ctx.send(f"Nie rozumiem daty `{day_text}`.")
            return
        self.db.execute("INSERT OR REPLACE INTO dictums VALUES (?, ?)", (day.isoformat(), text))
        await ctx.send(f"Zapisano słowo na dzień {day:{DATE_FMT}}: {text}")


async def setup(bot):
    await bot.add_cog(Slowo(bot))
