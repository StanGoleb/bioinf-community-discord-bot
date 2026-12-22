"""Wyzwiska: losowe przytyki z listy zarządzanej komendami; każdy może zgłosić nowe, zatwierdza admin bota."""

import logging
import random

import discord
from discord.ext import commands

from common.checks import admin_only, is_admin, permitted
from common.config import read_yaml

log = logging.getLogger("wyzwiska")
MAX_LENGTH = 300
MAX_PENDING = 3          # waiting proposals per person
ONLY_USERS = discord.AllowedMentions(everyone=False, roles=False, users=True)
NO_PINGS = discord.AllowedMentions.none()


class ReviewButton(discord.ui.DynamicItem[discord.ui.Button], template=r"wyzwisko:(?P<action>ok|no):(?P<id>\d+)"):
    """Approve/reject button; the proposal id is in custom_id, so it works after a restart too."""

    def __init__(self, action, proposal_id):
        self.action = action
        self.proposal_id = proposal_id
        ok = action == "ok"
        super().__init__(discord.ui.Button(label="Zatwierdź" if ok else "Odrzuć", custom_id=f"wyzwisko:{action}:{proposal_id}",
                                           style=discord.ButtonStyle.success if ok else discord.ButtonStyle.danger))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["action"], int(match["id"]))

    async def interaction_check(self, interaction):
        if is_admin(interaction.client, interaction.user):
            return True
        await interaction.response.send_message("Zatwierdza tylko admin bota.", ephemeral=True)
        return False

    async def callback(self, interaction):
        cog = interaction.client.get_cog("Wyzwiska")
        await interaction.response.edit_message(content=cog.review(self.proposal_id, self.action == "ok"), view=None,
                                                allowed_mentions=NO_PINGS)


def review_view(proposal_id):
    view = discord.ui.View(timeout=None)
    view.add_item(ReviewButton("ok", proposal_id))
    view.add_item(ReviewButton("no", proposal_id))
    return view


class Wyzwiska(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS insults (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL);"
                       "CREATE TABLE IF NOT EXISTS insult_proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "user_id INTEGER NOT NULL, text TEXT NOT NULL)")
        self.bot.add_dynamic_items(ReviewButton)
        if not self.db.one("SELECT 1 FROM insults LIMIT 1"):
            for text in read_yaml(self.bot.config["bot_dir"] / "seed" / "insults.yaml") or []:
                self.db.execute("INSERT INTO insults (text) VALUES (?)", (str(text),))

    def all(self):
        return self.db.all("SELECT id, text FROM insults ORDER BY id")

    def propose(self, user_id, text):
        """Saves a proposal; returns (id, None) or (None, reason)."""
        text = text.strip().strip('"').strip()
        if not text or len(text) > MAX_LENGTH:
            return None, f"Wyzwisko musi mieć od 1 do {MAX_LENGTH} znaków."
        known = [r["text"] for r in self.db.all("SELECT text FROM insults UNION ALL SELECT text FROM insult_proposals")]
        if text.casefold() in {k.casefold() for k in known}:
            return None, "Takie wyzwisko już jest na liście albo czeka na zatwierdzenie."
        if self.db.one("SELECT COUNT(*) AS n FROM insult_proposals WHERE user_id = ?", (user_id,))["n"] >= MAX_PENDING:
            return None, f"Masz już {MAX_PENDING} zgłoszenia w kolejce, poczekaj na decyzję."
        return self.db.execute("INSERT INTO insult_proposals (user_id, text) VALUES (?, ?)", (user_id, text)).lastrowid, None

    def review(self, proposal_id, approve):
        """Settles a proposal and returns the text for the reviewer."""
        row = self.db.one("SELECT text FROM insult_proposals WHERE id = ?", (proposal_id,))
        if not row:
            return "To zgłoszenie jest już rozpatrzone."
        self.db.execute("DELETE FROM insult_proposals WHERE id = ?", (proposal_id,))
        if not approve:
            return f"❌ Odrzucone: {row['text']}"
        cur = self.db.execute("INSERT INTO insults (text) VALUES (?)", (row["text"],))
        return f"✅ Dodane jako #{cur.lastrowid}: {row['text']}"

    @commands.command(help="zglos_wyzwisko tekst – zgłasza nowe wyzwisko do zatwierdzenia")
    @commands.guild_only()
    async def zglos_wyzwisko(self, ctx, *, text: str):
        proposal_id, problem = self.propose(ctx.author.id, text)
        if problem:
            await ctx.send(problem)
            return
        row = self.db.one("SELECT text FROM insult_proposals WHERE id = ?", (proposal_id,))
        for admin_id in self.bot.config.get("admins") or []:
            try:
                admin = self.bot.get_user(admin_id) or await self.bot.fetch_user(admin_id)
                await admin.send(f"Nowe wyzwisko od {ctx.author.mention}:\n> {row['text']}", view=review_view(proposal_id),
                                 allowed_mentions=NO_PINGS)
            except discord.HTTPException:
                log.warning("cannot send proposal %s to an admin, it waits in the list", proposal_id)
        await ctx.send("Zgłoszone, czeka na zatwierdzenie.")

    @commands.command(help="zgloszenia – wyzwiska czekające na zatwierdzenie")
    @admin_only()
    async def zgloszenia(self, ctx):
        rows = self.db.all("SELECT id, user_id, text FROM insult_proposals ORDER BY id LIMIT 10")
        if not rows:
            await ctx.send("Nic nie czeka.")
        for row in rows:
            await ctx.send(f"Od <@{row['user_id']}>:\n> {row['text']}", view=review_view(row["id"]), allowed_mentions=NO_PINGS)

    @commands.command(help="wyzwij @osoba – wyzywa osobę losowym wyzwiskiem")
    @permitted()
    async def wyzwij(self, ctx, user: discord.User):
        insults = self.all()
        if not insults:
            await ctx.send("Lista wyzwisk jest pusta.")
            return
        await ctx.send(f"{user.mention} {random.choice(insults)['text']}", allowed_mentions=ONLY_USERS)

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
