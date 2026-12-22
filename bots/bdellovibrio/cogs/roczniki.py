"""Roczniki: role i kanały roczników, absolwenci, Onboarding, coroczna zmiana roku.

Everything that touches the server goes through a plan: a list of actions, shown to an admin
first (`$rocznik plan`) and run only after clicking "Wykonaj". The yearly rollover runs the same
plan automatically, but only once the first plan was approved by hand (setting `approved`).
"""

import io
import itertools
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date

import discord
from discord.ext import commands, tasks
from discord.http import Route

from bots.bdellovibrio import cohorts as c
from bots.bdellovibrio.roles import fresh_roles, move_above
from common.checks import admin_only, is_admin
from common.config import read_yaml

log = logging.getLogger("roczniki")
CHANNEL_RW = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
# what the bot gets on cohort channels (capped by its server permissions; Discord rejects granting more)
BOT_PERMS = discord.Permissions(view_channel=True, send_messages=True, read_message_history=True, embed_links=True,
                                attach_files=True, add_reactions=True, use_external_emojis=True,
                                manage_channels=True, manage_messages=True)


@dataclass
class Action:
    text: str
    run: Callable[[], Awaitable[None]]


class PlanView(discord.ui.View):
    """Buttons under a plan. Only the admin who asked for it can run it."""

    def __init__(self, cog, author_id, actions, title):
        super().__init__(timeout=900)
        self.cog, self.author_id, self.actions, self.title = cog, author_id, actions, title
        self.run_button.label = f"Wykonaj ({len(actions)})"

    async def interaction_check(self, interaction):
        if interaction.user.id != self.author_id or not is_admin(self.cog.bot, interaction.user):
            await interaction.response.send_message("Tylko admin, który poprosił o plan.", ephemeral=True)
            return False
        return True

    @discord.ui.button(style=discord.ButtonStyle.danger)
    async def run_button(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(content=f"⏳ Wykonuję: {self.title}…", view=None)
        report = await self.cog.execute(self.actions)
        await interaction.followup.send(report)

    @discord.ui.button(label="Anuluj", style=discord.ButtonStyle.secondary)
    async def cancel_button(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(content=f"Anulowano: {self.title}.", view=None)


class Roczniki(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.cfg = bot.config.section("cohorts")
        self.pool = read_yaml(bot.asset("emoji_pool.yaml"))

    async def cog_load(self):
        self.db.script("""CREATE TABLE IF NOT EXISTS cohorts (
            year INTEGER NOT NULL, stage TEXT NOT NULL, emoji TEXT NOT NULL,
            role_id INTEGER NOT NULL, channel_id INTEGER,
            PRIMARY KEY (year, stage))""")
        self.rollover_loop.start()

    async def cog_unload(self):
        self.rollover_loop.cancel()

    # ---------- state helpers ----------

    @property
    def guild(self):
        return self.bot.guild

    def acad(self, today=None):
        r = self.cfg.get("rollover") or {}
        return c.academic_year(today or date.today(), r.get("month", 9), r.get("day", 1))

    def cohorts(self):
        return {(r["year"], r["stage"]): dict(r) for r in self.db.all("SELECT * FROM cohorts ORDER BY stage, year")}

    def save_cohort(self, year, stage, emoji, role_id, channel_id=None):
        self.db.execute("INSERT INTO cohorts VALUES (?, ?, ?, ?, ?) ON CONFLICT(year, stage) DO UPDATE SET "
                        "emoji = excluded.emoji, role_id = excluded.role_id, "
                        "channel_id = coalesce(excluded.channel_id, channel_id)",
                        (year, stage, emoji, role_id, channel_id))

    def access_role(self, key):
        """Access roles from config `roles: {key: {id, name}}`, looked up by id, then by name."""
        spec = (self.bot.config.get("roles") or {}).get(key) or {}
        role = self.guild.get_role(spec.get("id") or 0)
        return role or discord.utils.get(self.guild.roles, name=spec.get("name"))

    async def ensure_access_role(self, key):
        role = self.access_role(key)
        if not role:
            spec = self.bot.config["roles"][key]
            role = await self.guild.create_role(name=spec["name"], reason="roczniki: brakująca rola")
        return role

    async def log(self, text):
        log.info(text)
        if channel := self.bot.get_channel(self.cfg.get("log_channel_id") or 0):
            await channel.send(text[:1990])

    # ---------- the plan ----------

    async def build_plan(self):
        guild, acad, actions = self.guild, self.acad(), []
        known = self.cohorts()
        gap = self.cfg.get("emoji_gap_years", 6)

        for key, spec in (self.bot.config.get("roles") or {}).items():
            if not self.access_role(key):
                actions.append(Action(f"Utwórz rolę **{spec['name']}**", lambda k=key: self.ensure_access_role(k)))

        # adopt existing roles listed in config.seed, then make every role name canonical
        planned = dict(known)
        seed_channels = {(s["year"], s["stage"]): s["channel_id"] for s in self.cfg.get("seed") or [] if s.get("channel_id")}
        keep_names = {(s["year"], s["stage"]) for s in self.cfg.get("seed") or [] if s.get("keep_name")}
        for seed in self.cfg.get("seed") or []:
            year, stage, emoji = seed["year"], seed["stage"], seed["emoji"]
            if (year, stage) in known:
                continue
            role = guild.get_role(seed.get("role_id") or 0)
            if seed.get("role_id") and not role:
                actions.append(Action(f"⚠️ Pomiń {year}-{stage}: rola {seed['role_id']} nie istnieje", _noop))
                continue
            planned[(year, stage)] = {"year": year, "stage": stage, "emoji": emoji,
                                      "role_id": role.id if role else None, "channel_id": None}
            if role:
                actions.append(Action(f"Przejmij rolę **{role.name}** jako rocznik {year}-{stage}",
                                      lambda y=year, s=stage, e=emoji, r=role: _sync(self.save_cohort(y, s, e, r.id))))

        for (year, stage) in c.active_cohorts(acad):
            if (year, stage) not in planned:
                used = [(k[0], k[1], v["emoji"]) for k, v in planned.items()]
                emoji = c.pick_emoji(self.pool, stage, year, used, gap)
                planned[(year, stage)] = {"year": year, "stage": stage, "emoji": emoji, "role_id": None, "channel_id": None}

        for (year, stage), co in sorted(planned.items()):
            name = c.role_name(co["emoji"], year, stage)
            role = guild.get_role(co["role_id"] or 0)
            if not role:
                actions.append(Action(f"Utwórz rolę **{name}**", lambda co=co, n=name: self.create_cohort_role(co, n)))
            elif role.name != name:
                actions.append(Action(f"Zmień nazwę **{role.name}** → **{name}**",
                                      lambda r=role, n=name: r.edit(name=n, reason="roczniki: nazwa kanoniczna")))
            channel = guild.get_channel(co["channel_id"] or 0)
            old = guild.get_channel(seed_channels.get((year, stage)) or 0)
            if old and old != channel:
                canon = old.name if (year, stage) in keep_names else c.channel_name(co["emoji"], year, stage)
                what = "kategoria, uprawnienia" if canon == old.name else "kategoria, nazwa, uprawnienia"
                actions.append(Action(f"Przejmij kanał **#{old.name}** jako **#{canon}** ({what}; wiadomości zostają)",
                                      lambda ch=old, y=year, s=stage, n=canon: self.adopt_channel(ch, y, s, n)))
                if channel:
                    actions.append(self.delete_empty_action(channel))
                continue
            if self.cfg.get("category_id") and not channel:
                actions.append(Action(f"Utwórz prywatny kanał **#{c.channel_name(co['emoji'], year, stage)}**",
                                      lambda y=year, s=stage: self.create_cohort_channel(y, s)))
            elif channel and role and channel.overwrites != self.cohort_overwrites(role):
                actions.append(Action(f"Ustaw uprawnienia **#{channel.name}**: tylko rocznik i boty",
                                      lambda ch=channel, r=role: ch.edit(overwrites=self.cohort_overwrites(r),
                                                                         reason="roczniki: dostęp do kanału rocznika")))

        if todo := self.style_todo(planned, acad):
            actions.append(Action(f"Ułóż role roczników na liście (aktywne osobno, kolor, pozycja): {', '.join(todo)}",
                                  self.style_cohorts))

        for cid in self.cfg.get("retire_channels") or []:
            if ch := guild.get_channel(cid):
                actions.append(self.delete_empty_action(ch))

        actions += self.member_actions(planned, acad)

        if (self.bot.config.get("onboarding") or {}).get("enabled"):
            actions.append(Action("Zsynchronizuj Onboarding (opcje roczników, opisy, kanały domyślne)", self.sync_onboarding))
        actions.append(Action(f"Zapisz rok akademicki {acad}/{acad + 1} jako obsłużony",
                              lambda: _sync(self.db.set_setting("rollover_year", acad))))
        return actions

    def member_actions(self, planned, acad):
        """member + BIBS for everyone with a cohort role, absolwent for finished cohorts."""
        guild = self.guild
        want = {"member": set(), "bibs": set(), "absolwent": set()}
        for (year, stage), co in planned.items():
            role = guild.get_role(co["role_id"] or 0)
            for m in (role.members if role else []):
                want["member"].add(m)
                want["bibs"].add(m)
                if c.is_finished(year, stage, acad):
                    want["absolwent"].add(m)
        actions = []
        for key, members in want.items():
            role = self.access_role(key)
            missing = sorted((m for m in members if not role or role not in m.roles), key=lambda m: m.display_name)
            if missing:
                names = ", ".join(m.display_name for m in missing)
                actions.append(Action(f"Nadaj **{key}** {len(missing)} osobom: {names}",
                                      lambda k=key, ms=missing: self.add_role_to(k, ms)))
        return actions

    def style_todo(self, planned, acad):
        """Names of cohorts whose role is missing or looks wrong: active ones are shown separately, all have a colour
        and sit above `member`, whose colour would win otherwise."""
        member, todo = self.access_role("member"), []
        for (year, stage), co in sorted(planned.items()):
            role = self.guild.get_role(co["role_id"] or 0)
            if (not role or role.hoist != c.is_active(year, stage, acad) or not role.colour.value
                    or (member and role < member)):
                todo.append(c.role_name(co["emoji"], year, stage))
        return todo

    async def style_cohorts(self):
        acad, cohorts = self.acad(), sorted(self.cohorts().items())
        fresh = {r.id: r for r in await fresh_roles(self.guild)}
        used = {r.colour.value for r in fresh.values()}
        for (year, stage), co in cohorts:
            role, change = fresh.get(co["role_id"]), {}
            if not role:
                continue
            if role.hoist != c.is_active(year, stage, acad):
                change["hoist"] = not role.hoist
            if not role.colour.value:
                color = c.pick_color(self.cfg.get("colors") or [], used)
                change["colour"] = discord.Colour(color)
                used.add(color)
            if change:
                await role.edit(reason="roczniki: wygląd na liście", **change)
        ids = [co["role_id"] for _, co in cohorts if co["role_id"] in fresh]
        for rid in ids:  # oldest first, so the newest cohort ends up highest
            now = {r.id: r for r in await fresh_roles(self.guild)}
            if (member := self.access_role("member")) and now[rid] < now[member.id]:
                anchor = max((now[i] for i in ids if i != rid), default=now[member.id])
                await move_above(self.guild, rid, max(anchor, now[member.id]).id, "roczniki: kolejność na liście")

    async def create_cohort_role(self, co, name):
        role = await self.guild.create_role(name=name, reason="roczniki: nowy rocznik")
        co["role_id"] = role.id
        self.save_cohort(co["year"], co["stage"], co["emoji"], role.id)

    def cohort_overwrites(self, role):
        """Only the cohort and the bot see a cohort channel; admins without that role don't."""
        me = self.guild.me
        bot = discord.PermissionOverwrite.from_pair(BOT_PERMS & me.guild_permissions, discord.Permissions.none())
        overwrites = {self.guild.default_role: discord.PermissionOverwrite(view_channel=False), me: bot, role: CHANNEL_RW}
        for rid in self.cfg.get("bot_roles") or []:  # other bots of the server
            if bot_role := self.guild.get_role(rid):
                overwrites[bot_role] = CHANNEL_RW
        return overwrites

    async def adopt_channel(self, channel, year, stage, name):
        co = self.cohorts()[(year, stage)]
        role = self.guild.get_role(co["role_id"])
        await channel.edit(name=name, category=self.guild.get_channel(self.cfg["category_id"]),
                           overwrites=self.cohort_overwrites(role), reason="roczniki: przejęcie kanału rocznika")
        self.save_cohort(year, stage, co["emoji"], co["role_id"], channel.id)

    def delete_empty_action(self, channel):
        note = "" if channel.last_message_id is None else " ⚠️ ma wiadomości, bot go nie usunie"
        return Action(f"Usuń pusty kanał **#{channel.name}** ({channel.category}){note}",
                      lambda ch=channel: self.delete_if_empty(ch))

    async def delete_if_empty(self, channel):
        async for _ in channel.history(limit=1):
            raise RuntimeError("kanał ma wiadomości, zostawiam")
        await channel.delete(reason="roczniki: pusty kanał zastąpiony kanałem rocznika")

    async def create_cohort_channel(self, year, stage):
        co = self.cohorts()[(year, stage)]
        role = self.guild.get_role(co["role_id"])
        channel = await self.guild.create_text_channel(
            c.channel_name(co["emoji"], year, stage), overwrites=self.cohort_overwrites(role),
            category=self.guild.get_channel(self.cfg["category_id"]),
            topic=f"Prywatny kanał rocznika {role.name}", reason="roczniki: kanał rocznika")
        self.save_cohort(year, stage, co["emoji"], co["role_id"], channel.id)

    async def add_role_to(self, key, members):
        role = await self.ensure_access_role(key)
        for m in members:
            await m.add_roles(role, reason="roczniki: uzupełnienie ról")

    async def execute(self, actions):
        done = []
        for a in actions:
            try:
                await a.run()
                done.append(f"✅ {a.text}")
            except Exception as e:  # keep going, report what failed
                log.exception("action failed: %s", a.text)
                done.append(f"❌ {a.text}: {e}")
        self.db.set_setting("approved", 1)
        report = "\n".join(done)
        await self.log(f"Roczniki – wykonano plan:\n{report}")
        return _clip(report)

    # ---------- Onboarding ----------

    async def sync_onboarding(self):
        cfg, acad, guild = self.bot.config["onboarding"], self.acad(), self.guild
        current = await self.bot.http.request(Route("GET", "/guilds/{guild_id}/onboarding", guild_id=guild.id))
        old_prompts = current.get("prompts") or []
        snowflake = discord.utils.time_snowflake(discord.utils.utcnow())
        member, bibs = await self.ensure_access_role("member"), await self.ensure_access_role("bibs")

        options = []
        known = self.cohorts()
        for year, stage in c.active_cohorts(acad):
            co = known.get((year, stage))
            if not co:
                log.warning("onboarding: brak rocznika %s-%s w bazie, pomijam", year, stage)
                continue
            options.append({"emoji_name": co["emoji"], "title": c.option_title(year, stage),
                            "description": c.describe(year, stage, acad),
                            "role_ids": [co["role_id"], member.id, bibs.id], "channel_ids": []})
        options += [await self.onboarding_option(o) for o in cfg.get("extra_options") or []]

        # the first prompt is always "who are you"; extra ones are matched by title, so people keep their answers
        main = {"title": cfg.get("title", "Kim jesteś?"), "single_select": True, "required": True, "options": options}
        prompts = [(main, old_prompts[0] if old_prompts else {})]
        for q in cfg.get("extra_prompts") or []:
            prompt = {"title": q["title"], "single_select": q.get("single_select", True), "required": q.get("required", False),
                      "options": [await self.onboarding_option(o) for o in q["options"]]}
            prompts.append((prompt, next((p for p in old_prompts[1:] if p["title"] == q["title"]), {})))
        ids = itertools.count(snowflake)
        for prompt, old in prompts:
            prompt.update(id=old.get("id") or str(next(ids)), type=0, in_onboarding=True)
            old_ids = {o["title"]: o["id"] for o in old.get("options", [])}
            for o in prompt["options"]:
                o["id"] = old_ids.get(o["title"]) or str(next(ids))

        payload = {
            "prompts": [prompt for prompt, _ in prompts],
            "default_channel_ids": [str(i) for i in cfg.get("default_channels") or []],
            "enabled": True, "mode": 0,
        }
        await self.bot.http.request(Route("PUT", "/guilds/{guild_id}/onboarding", guild_id=guild.id),
                                    json=payload, reason="roczniki: sync onboardingu")

    async def onboarding_option(self, spec):
        """Config option {emoji, title, description, roles: [role keys], channels: [ids]} in Discord's format."""
        return {"emoji_name": spec["emoji"], "title": spec["title"], "description": spec.get("description", ""),
                "role_ids": [(await self.ensure_access_role(k)).id for k in spec.get("roles") or []],
                "channel_ids": spec.get("channels") or []}

    # ---------- one-time channel access migration ----------

    def cohort_role_ids(self):
        ids = {co["role_id"] for co in self.cohorts().values()}
        return ids | {s["role_id"] for s in self.cfg.get("seed") or [] if s.get("role_id")}

    def channel_plan(self, check_members=True):
        """Replace per-cohort overwrites on shared channels with one overwrite per access role.

        config `channel_access: {role key: [channel or category ids]}`. The new overwrite copies
        the union of the removed cohort overwrites, so the access level stays the same.
        A listed channel always gets the role. A channel that is only inside a listed category
        gets it only if it had cohort overwrites: private project channels there stay closed.
        """
        guild = self.guild
        cohort_role_ids = self.cohort_role_ids()
        targets, listed = {}, set()
        for key, ids in (self.bot.config.get("channel_access") or {}).items():
            for cid in ids:
                ch = guild.get_channel(cid)
                if not ch:
                    continue
                listed.add(ch)
                for x in [ch, *getattr(ch, "channels", [])]:
                    if key not in targets.setdefault(x, []):
                        targets[x].append(key)

        member = self.access_role("member")
        holders = {m for rid in cohort_role_ids if guild.get_role(rid) for m in guild.get_role(rid).members}
        missing_member = [m for m in holders if not member or member not in m.roles]
        if check_members and missing_member:
            return [Action(f"⚠️ Najpierw `$rocznik plan`: {len(missing_member)} osób z rocznikiem nie ma jeszcze member", _noop)]

        actions = []
        for ch, keys in sorted(targets.items(), key=lambda t: t[0].position):
            perms = ch.permissions_for(guild.me)
            if not (perms.view_channel and perms.manage_roles):
                # hidden channels come obfuscated (no name, no overwrites): editing them blind would wipe access
                actions.append(Action(f"⚠️ Pomiń kanał {ch.id}: bot go nie widzi albo nie może zmieniać uprawnień", _noop))
                continue
            removed = {t: o for t, o in ch.overwrites.items() if isinstance(t, discord.Role) and t.id in cohort_role_ids}
            if not removed and ch not in listed:
                continue
            allow = discord.Permissions.none()
            for o in removed.values():
                allow |= o.pair()[0]
            if allow.value == 0:
                allow = discord.Permissions(view_channel=True, send_messages=True, read_message_history=True)
            added = [k for k in keys if not (r := self.access_role(k)) or r not in ch.overwrites]
            if removed or added:
                minus = ", ".join(r.name for r in removed) or "–"
                plus = ", ".join(self.bot.config["roles"][k]["name"] for k in added) or "–"
                actions.append(Action(f"#{ch.name}: usuń [{minus}], dodaj [{plus}]",
                                      lambda ch=ch, removed=removed, keys=keys, allow=allow:
                                      self.apply_access(ch, removed, keys, allow)))
        return actions

    async def apply_access(self, channel, removed, keys, allow):
        new = {t: o for t, o in channel.overwrites.items() if t not in removed}
        for key in keys:
            role = await self.ensure_access_role(key)
            new.setdefault(role, discord.PermissionOverwrite.from_pair(allow, discord.Permissions.none()))
        await channel.edit(overwrites=new, reason="roczniki: dostęp przez role")

    # ---------- welcome ----------

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        welcome = self.bot.config.get("welcome") or {}
        member = self.access_role("member") if self.guild else None
        if not welcome.get("enabled") or not member or after.guild != self.guild:
            return
        if member in after.roles and member not in before.roles:
            shown = {co["role_id"] for co in self.cohorts().values()}
            shown |= {r.id for r in map(self.access_role, ("student_uw", "opiekun")) if r}
            label = next((r.name for r in after.roles if r.id in shown), "")
            channel = self.bot.get_channel(welcome["channel_id"])
            if channel:
                await channel.send(welcome.get("text", "Witaj {mention}! {role} 🎉").format(mention=after.mention, role=label))

    # ---------- yearly rollover ----------

    @tasks.loop(hours=6)
    async def rollover_loop(self):
        if not self.cfg.get("auto_rollover") or not self.guild:
            return
        if not self.db.get_setting("approved"):
            return  # first plan must be approved by hand
        if int(self.db.get_setting("rollover_year", 0)) >= self.acad():
            return
        actions = await self.build_plan()
        await self.log(f"Roczniki: nowy rok akademicki {self.acad()}/{self.acad() + 1}, wykonuję {len(actions)} kroków.")
        await self.execute(actions)

    @rollover_loop.before_loop
    async def before_rollover(self):
        await self.bot.wait_until_ready()

    # ---------- commands ----------

    @commands.group(name="rocznik", invoke_without_command=True, help="rocznik – stan roczników (admin)")
    @admin_only()
    @commands.guild_only()
    async def rocznik(self, ctx):
        acad, lines = self.acad(), []
        for (year, stage), co in self.cohorts().items():
            role = self.guild.get_role(co["role_id"])
            state = "aktywny" if c.is_active(year, stage, acad) else ("absolwenci" if c.is_finished(year, stage, acad) else "")
            lines.append(f"{co['emoji']} {year}-{stage}: {role.mention if role else '⚠️ brak roli'} "
                         f"({len(role.members) if role else 0} os.) {state}")
        head = f"Rok akademicki {acad}/{acad + 1}, obsłużony: {self.db.get_setting('rollover_year', 'nigdy')}"
        await ctx.send(head + "\n" + ("\n".join(lines) or "Brak roczników w bazie, użyj `rocznik plan`."),
                       allowed_mentions=discord.AllowedMentions.none())

    @rocznik.command(name="plan", help="rocznik plan – podgląd zmian w rolach, kanałach i Onboardingu, z przyciskiem Wykonaj")
    @admin_only()
    @commands.guild_only()
    async def plan(self, ctx):
        await self.send_plan(ctx, await self.build_plan(), "plan roczników")

    @rocznik.command(name="kanaly", help="rocznik kanaly – podgląd migracji dostępu do kanałów na role member/BIBS")
    @admin_only()
    @commands.guild_only()
    async def kanaly(self, ctx):
        await self.send_plan(ctx, self.channel_plan(), "migracja kanałów")

    async def send_plan(self, ctx, actions, title):
        await send_plan(self, ctx, actions, title)


async def send_plan(cog, ctx, actions, title):
    """Show a plan with Wykonaj/Anuluj buttons; `cog.execute(actions)` runs it."""
    real = [a for a in actions if a.run is not _noop]
    text = "\n".join(f"{i}. {a.text}" for i, a in enumerate(actions, 1)) or "Nic do zrobienia."
    view = PlanView(cog, ctx.author.id, real, title) if real else None
    header = f"**{title}** – {len(real)} kroków. Nic się nie dzieje, dopóki nie klikniesz Wykonaj."
    if len(text) > 1800:
        await ctx.send(header, file=discord.File(io.BytesIO(text.encode()), filename="plan.txt"), view=view)
    else:
        await ctx.send(f"{header}\n{text}", view=view, allowed_mentions=discord.AllowedMentions.none())


async def _noop():
    pass


async def _sync(_):
    """Wrap a plain call as an awaitable action."""


def _clip(text, limit=1900):
    return text if len(text) <= limit else text[:limit] + "\n… (pełny raport na kanale logów)"


async def setup(bot):
    await bot.add_cog(Roczniki(bot))
