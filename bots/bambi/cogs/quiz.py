"""Quiz: guess the song from its lines; a button reveals one more line."""

import logging

import discord
from discord.ext import commands

from bots.bambi.quiz import MAX_LINES, Round, is_correct
from common.config import read_yaml

log = logging.getLogger("quiz")
TIMEOUT = 15 * 60
NO_PINGS = discord.AllowedMentions.none()


class GuessModal(discord.ui.Modal, title="Jaka to piosenka?"):
    answer = discord.ui.TextInput(label="Tytuł", max_length=100)

    def __init__(self, view):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction):
        await self.view.guess(interaction, self.answer.value)


class QuizView(discord.ui.View):
    def __init__(self, cog, channel_id, round_):
        super().__init__(timeout=TIMEOUT)
        self.cog = cog
        self.channel_id = channel_id
        self.round = round_
        self.message = None
        self.done = False

    def text(self, ending=None):
        lines = "\n".join(f"> {line}" for line in self.round.lines)
        return f"🎤 **Jaka to piosenka?**\n{lines}\n" + (ending or f"Do zdobycia: **{self.round.points}** pkt")

    def close(self):
        """Marks the round as finished; False when somebody was faster."""
        if self.done:
            return False
        self.done = True
        self.cog.active.pop(self.channel_id, None)
        self.stop()
        return True

    async def guess(self, interaction, answer):
        if self.done:
            await interaction.response.send_message("Ta runda już się skończyła.", ephemeral=True)
            return
        if not is_correct(answer, self.round.song):
            await interaction.response.send_message(f"❌ {interaction.user.display_name}: {answer}",
                                                    allowed_mentions=NO_PINGS)
            return
        points = self.round.points
        self.close()
        total = self.cog.add_points(interaction.user.id, points)
        await interaction.response.edit_message(
            content=self.text(f"✅ {interaction.user.mention} zgaduje: **{self.round.song}** (+{points} pkt, razem {total})"),
            view=None, allowed_mentions=NO_PINGS)

    @discord.ui.button(label="Zgaduję", emoji="🎯", style=discord.ButtonStyle.success)
    async def guess_button(self, interaction, _):
        await interaction.response.send_modal(GuessModal(self))

    @discord.ui.button(label="Podaj jeszcze wers", emoji="➕", style=discord.ButtonStyle.primary)
    async def hint_button(self, interaction, button):
        self.round.hint()
        button.disabled = not self.round.can_hint
        await interaction.response.edit_message(content=self.text(), view=self)

    @discord.ui.button(label="Poddaję się", emoji="🏳️", style=discord.ButtonStyle.secondary)
    async def give_up_button(self, interaction, _):
        if self.close():
            await interaction.response.edit_message(content=self.text(f"🏳️ To było: **{self.round.song}**"), view=None)

    async def on_timeout(self):
        if self.close() and self.message:
            try:
                await self.message.edit(content=self.text(f"⏰ Koniec czasu. To było: **{self.round.song}**"), view=None)
            except discord.HTTPException:
                log.warning("cannot edit the expired quiz message")


class Quiz(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.songs = read_yaml(bot.asset("wers.yaml"))
        self.active = {}   # channel id -> view

    async def cog_load(self):
        self.db.script("CREATE TABLE IF NOT EXISTS quiz_points (user_id INTEGER PRIMARY KEY, points INTEGER NOT NULL)")

    def add_points(self, user_id, points):
        self.db.execute("INSERT INTO quiz_points (user_id, points) VALUES (?, ?) "
                        "ON CONFLICT(user_id) DO UPDATE SET points = points + excluded.points", (user_id, points))
        return self.db.one("SELECT points FROM quiz_points WHERE user_id = ?", (user_id,))["points"]

    @commands.command(help=f"quiz [n] – zgadnij piosenkę po n wersach (domyślnie 1, najwyżej {MAX_LINES})")
    @commands.guild_only()
    async def quiz(self, ctx, n: commands.Range[int, 1, MAX_LINES] = 1):
        if view := self.active.get(ctx.channel.id):
            link = f" {view.message.jump_url}" if view.message else ""
            await ctx.send(f"Tu już trwa runda.{link}")
            return
        view = QuizView(self, ctx.channel.id, Round(self.songs, n))
        self.active[ctx.channel.id] = view
        try:
            view.message = await ctx.send(view.text(), view=view)
        except discord.HTTPException:
            view.close()
            raise

    @commands.command(help="ranking – najlepsi w quizie")
    @commands.guild_only()
    async def ranking(self, ctx):
        rows = self.db.all("SELECT user_id, points FROM quiz_points ORDER BY points DESC, user_id LIMIT 10")
        lines = [f"{i}. <@{row['user_id']}>: {row['points']} pkt" for i, row in enumerate(rows, 1)]
        await ctx.send("🏆 **Ranking quizu**\n" + "\n".join(lines) if lines else "Ranking jest pusty. Zacznij od `@quiz`.",
                       allowed_mentions=NO_PINGS)


async def setup(bot):
    await bot.add_cog(Quiz(bot))
