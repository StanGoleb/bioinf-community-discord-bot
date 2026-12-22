"""Zarząd: rola zarządu, weterani zarządu i sala tronowa z archiwum kadencji.

`$zarzad zmiana @prezes @b ...` hands the board over (the first person becomes Prezes): people leaving get the veteran role, the
current board channel moves to the archive category (its board keeps reading and writing
there, the new board does not see it) and a fresh channel with the same settings takes its
place. Like roczniki, every change is a plan shown first and run only after "Wykonaj".
"""

import logging
import re
from datetime import date

import discord
from discord.ext import commands

from bots.bdellovibrio import cohorts as c
from bots.bdellovibrio.cogs.roczniki import CHANNEL_RW, Action, _clip, _noop, send_plan
from common.checks import admin_only

log = logging.getLogger("zarzad")
HIDDEN = discord.PermissionOverwrite(view_channel=False)


def board_diff(old, new):
    """Members leaving and joining the board, as sorted lists."""
    key = lambda m: m.display_name.lower()  # noqa: E731
    return sorted(set(old) - set(new), key=key), sorted(set(new) - set(old), key=key)


def place_above(order, role_id, anchor_id):
    """Role ids from lowest to highest, with role_id moved to just above anchor_id."""
    new = [i for i in order if i != role_id]
    new.insert(new.index(anchor_id) + 1, role_id)
    return new


def archive_name(base, today):
    """Old board channels already carry their term year; older ones get the handover date."""
    return base if re.search(r"-\d{4}$", base) else f"{base}-do-{today:%Y-%m}"


def term_name(base, today):
    """Board channel of the term: the year the academic year ends (handover in Dec 2026 -> 2027)."""
    return f"{base}-{c.academic_year(today) + 1}"


def archive_overwrites(overwrites, board_role, old_board):
    """Archived channel: drop the board role, keep everything else, give the old board RW one by one."""
    new = {t: o for t, o in overwrites.items() if t != board_role}
    for m in old_board:
        new[m] = CHANNEL_RW
    return new


class Zarzad(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.cfg = bot.config.section("board")

    @property
    def guild(self):
        return self.bot.guild

    def role(self, key):
        spec = self.cfg.get(key) or {}
        return self.guild.get_role(spec.get("id") or 0) or discord.utils.get(self.guild.roles, name=spec.get("name"))

    def channel(self):
        cid = int(self.db.get_setting("board_channel_id", 0)) or self.cfg.get("channel_id") or 0
        return self.guild.get_channel(cid)

    def archive(self):
        cid = int(self.db.get_setting("board_archive_id", 0)) or self.cfg.get("archive_category_id") or 0
        return self.guild.get_channel(cid)

    async def ensure_role(self, key):
        spec, role = self.cfg[key], self.role(key)
        look = {"colour": discord.Colour(spec["color"]), "hoist": True} if spec.get("color") else {}
        if not role:
            role = await self.guild.create_role(name=spec["name"], reason="zarząd: brakująca rola", **look)
        elif role.name != spec["name"] or (look and (role.colour != look["colour"] or not role.hoist)):
            await role.edit(name=spec["name"], reason="zarząd: nazwa roli", **look)
        return role

    async def log(self, text):
        log.info(text)
        cid = (self.bot.config.get("cohorts") or {}).get("log_channel_id") or 0
        if channel := self.bot.get_channel(cid):
            await channel.send(text[:1990])

    async def execute(self, actions):
        done = []
        for a in actions:
            try:
                await a.run()
                done.append(f"✅ {a.text}")
            except Exception as e:  # keep going, report what failed
                log.exception("action failed: %s", a.text)
                done.append(f"❌ {a.text}: {e}")
        report = "\n".join(done)
        await self.log(f"Zarząd – wykonano plan:\n{report}")
        return _clip(report)

    # ---------- the plan ----------

    def setup_actions(self):
        """Board and veteran roles with their names, board channel and archive category."""
        actions = []
        for key, what in (("role", "zarządu"), ("veteran_role", "weteranów zarządu")):
            name, role = self.cfg[key]["name"], self.role(key)
            if not role:
                actions.append(Action(f"Utwórz rolę {what} **{name}**", lambda k=key: self.ensure_role(k)))
            elif role.name != name:
                actions.append(Action(f"Zmień nazwę **{role.name}** → **{name}**", lambda k=key: self.ensure_role(k)))
        if not self.channel():
            actions.append(Action(f"Utwórz prywatny kanał **#{self.cfg['channel_name']}** dla zarządu",
                                  self.create_channel))
        if not self.archive():
            actions.append(Action(f"Utwórz ukrytą kategorię **{self.cfg['archive_name']}**", self.create_archive))
        return actions

    async def create_channel(self):
        role = await self.ensure_role("role")
        ow = {self.guild.default_role: HIDDEN, self.guild.me: CHANNEL_RW, role: CHANNEL_RW}
        name = term_name(self.cfg["channel_name"], date.today())
        ch = await self.guild.create_text_channel(name, overwrites=ow, reason="zarząd: kanał zarządu")
        self.db.set_setting("board_channel_id", ch.id)

    async def create_archive(self):
        ow = {self.guild.default_role: HIDDEN, self.guild.me: CHANNEL_RW}
        cat = await self.guild.create_category(self.cfg["archive_name"], overwrites=ow, reason="zarząd: archiwum")
        self.db.set_setting("board_archive_id", cat.id)

    def change_plan(self, new_board, today=None):
        actions = self.setup_actions()
        role, vet = self.role("role"), self.role("veteran_role")
        old_board = list(role.members) if role else []
        leaving, joining = board_diff(old_board, new_board)
        channel = self.channel()
        if channel and old_board and leaving:
            name = archive_name(channel.name, today or date.today())
            fresh = term_name(self.cfg["channel_name"], today or date.today())
            who = ", ".join(m.display_name for m in sorted(old_board, key=lambda m: m.display_name.lower()))
            warn = " ⚠️ ta sama nazwa co stary kanał" if fresh == name else ""
            actions.append(Action(f"Przenieś **#{channel.name}** do archiwum jako **#{name}**; piszą i czytają tam dalej "
                                  f"tylko: {who}. Na jego miejscu nowy pusty **#{fresh}** dla nowego zarządu{warn}",
                                  lambda ch=channel, n=name, f=fresh, ob=old_board: self.rotate_channel(ch, n, f, ob)))
        for m in leaving:
            actions.append(Action(f"**{m.display_name}**: zabierz {role.name if role else 'zarząd'}, "
                                  f"nadaj {vet.name if vet else self.cfg['veteran_role']['name']}",
                                  lambda m=m: self.leave(m)))
        for m in joining:
            actions.append(Action(f"**{m.display_name}**: nadaj {self.cfg['role']['name']}", lambda m=m: self.join(m)))
        if new_board:
            actions += self.prezes_plan(new_board[0])
        return actions

    async def rotate_channel(self, channel, name, fresh_name, old_board):
        role, archive = await self.ensure_role("role"), self.archive()
        if not archive:
            await self.create_archive()
            archive = self.archive()
        fresh = await channel.clone(name=fresh_name, reason="zarząd: nowa kadencja")
        await fresh.edit(position=channel.position)
        self.db.set_setting("board_channel_id", fresh.id)
        await channel.edit(name=name, category=archive, overwrites=archive_overwrites(channel.overwrites, role, old_board),
                           reason="zarząd: archiwum kadencji")

    async def leave(self, member):
        role, vet = await self.ensure_role("role"), await self.ensure_role("veteran_role")
        await member.remove_roles(role, reason="zarząd: koniec kadencji")
        await member.add_roles(vet, reason="zarząd: weteran")

    async def join(self, member):
        await member.add_roles(await self.ensure_role("role"), reason="zarząd: nowa kadencja")

    # ---------- commands ----------

    @commands.group(name="zarzad", invoke_without_command=True, help="zarzad – skład zarządu i weteranów (admin)")
    @admin_only()
    @commands.guild_only()
    async def zarzad(self, ctx):
        lines = []
        for key, label in (("prezes_role", "Prezes"), ("role", "Zarząd"), ("veteran_role", "Weterani")):
            role = self.role(key)
            names = ", ".join(sorted(m.display_name for m in role.members)) if role else "⚠️ brak roli"
            lines.append(f"**{label}** ({role.mention if role else self.cfg[key]['name']}): {names or '–'}")
        ch, arch = self.channel(), self.archive()
        lines.append(f"Kanał: {ch.mention if ch else '⚠️ brak'}, archiwum: {arch.name if arch else '⚠️ brak'}")
        await ctx.send("\n".join(lines), allowed_mentions=discord.AllowedMentions.none())

    @zarzad.command(name="plan", help="zarzad plan – nazwy ról, kanał zarządu i archiwum (bez zmiany składu)")
    @admin_only()
    @commands.guild_only()
    async def plan(self, ctx):
        await send_plan(self, ctx, self.setup_actions(), "zarząd: ustawienia")

    @zarzad.command(name="zmiana", help="zarzad zmiana @prezes @osoba ... – cały nowy skład, pierwszy to prezes")
    @admin_only()
    @commands.guild_only()
    async def zmiana(self, ctx, members: commands.Greedy[discord.Member]):
        if not members:
            await ctx.send("Podaj cały nowy skład, prezes pierwszy: `$zarzad zmiana @prezes @osoba ...`")
            return
        await send_plan(self, ctx, self.change_plan(members), "zmiana zarządu")

    @zarzad.command(name="weterani", help="zarzad weterani @osoba ... – nadaj rolę weterana zarządu, z przyciskiem Wykonaj")
    @admin_only()
    @commands.guild_only()
    async def weterani(self, ctx, members: commands.Greedy[discord.Member]):
        vet = self.role("veteran_role")
        todo = [m for m in members if not vet or vet not in m.roles]
        name = self.cfg["veteran_role"]["name"]
        actions = self.setup_actions() + [
            Action(f"**{m.display_name}**: nadaj {name}",
                   lambda m=m: self.add_veteran(m)) for m in todo]
        await send_plan(self, ctx, actions, "weterani zarządu")

    def prezes_plan(self, member):
        spec, role = self.cfg["prezes_role"], self.role("prezes_role")
        actions = []
        if not role:
            actions.append(Action(f"Utwórz rolę **{spec['name']}** (kolor #{spec['color']:06x}, osobno na liście)",
                                  lambda: self.ensure_role("prezes_role")))
        clash = [r.name for r in self.guild.roles if r.colour.value == spec["color"] and r != role]
        if clash:
            actions.append(Action(f"⚠️ Kolor #{spec['color']:06x} ma już: {', '.join(clash)}", _noop))
        for m in (role.members if role else []):
            if m != member:
                actions.append(Action(f"**{m.display_name}**: zabierz {spec['name']}",
                                      lambda m=m: self.drop_prezes(m)))
        if not role or role not in member.roles:
            actions.append(Action(f"**{member.display_name}**: nadaj {spec['name']} (rola nad najwyższą rolą tej osoby, "
                                  "żeby było widać kolor)", lambda: self.give_prezes(member)))
        elif member.top_role < self.guild.me.top_role and member.colour != role.colour:
            actions.append(Action(f"**{member.display_name}**: przesuń {spec['name']} nad najwyższą rolę tej osoby (kolor)",
                                  lambda: self.raise_above_roles_of(member, role)))
        return actions

    async def drop_prezes(self, member):
        await member.remove_roles(await self.ensure_role("prezes_role"), reason="zarząd: koniec kadencji prezesa")

    async def give_prezes(self, member):
        role = await self.ensure_role("prezes_role")
        await member.add_roles(role, reason="zarząd: prezes")
        await self.raise_above_roles_of(member, role)

    async def raise_above_roles_of(self, member, role):
        """Put the role just above the member's other roles, so its colour shows. Uses fresh positions: right after
        create_role the cached ones are stale, and Role.edit(position=...) then silently drops the role."""
        fresh = sorted(r for r in await self.guild.fetch_roles() if not r.is_default())
        top = next(r for r in fresh if r.id == self.guild.me.top_role.id)
        held = {r.id for r in member.roles}
        below = [r for r in fresh if r < top and r != role]
        anchor = below[-1] if any(r.id in held and r > top for r in fresh) else max(r for r in below if r.id in held)
        order = place_above([r.id for r in fresh], role.id, anchor.id)
        now = {r.id: r for r in fresh}
        moved = {now[i]: pos for pos, i in enumerate(order, 1) if now[i].position != pos}
        if moved:
            await self.guild.edit_role_positions(moved, reason="zarząd: kolor prezesa widoczny")

    async def add_veteran(self, member):
        await member.add_roles(await self.ensure_role("veteran_role"), reason="zarząd: weteran")


async def setup(bot):
    await bot.add_cog(Zarzad(bot))
