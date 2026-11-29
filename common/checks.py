"""Command permissions from config.

config:
    admins: [user_id, ...]              # may run everything
    permissions:
      <command name>: {roles: [role_id], users: [user_id]}
Commands without an entry are open to everyone. Use `@permitted()` on a command,
or `@admin_only()` for commands that must never be opened up by config.
"""

from discord.ext import commands


class NoPermission(commands.CheckFailure):
    pass


def is_admin(bot, user):
    return user.id in (bot.config.get("admins") or [])


def is_permitted(bot, user, command_name):
    if is_admin(bot, user):
        return True
    rule = (bot.config.get("permissions") or {}).get(command_name)
    if rule is None:
        return True
    if user.id in (rule.get("users") or []):
        return True
    role_ids = {r.id for r in getattr(user, "roles", [])}
    return bool(role_ids & set(rule.get("roles") or []))


def permitted():
    async def predicate(ctx):
        if is_permitted(ctx.bot, ctx.author, ctx.command.qualified_name):
            return True
        raise NoPermission(f"Nie masz uprawnień do komendy `{ctx.command.qualified_name}`.")
    return commands.check(predicate)


def admin_only():
    async def predicate(ctx):
        if is_admin(ctx.bot, ctx.author):
            return True
        raise NoPermission("Ta komenda jest tylko dla adminów bota.")
    return commands.check(predicate)
