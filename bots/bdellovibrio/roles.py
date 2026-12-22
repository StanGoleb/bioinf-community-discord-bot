"""Role order helpers shared by the cogs.

Positions always come from fetch_roles(): right after create_role the cached ones are stale,
and Role.edit(position=...) then silently drops the role from the move.
"""


def place_above(order, role_id, anchor_id):
    """Role ids from lowest to highest, with role_id moved to just above anchor_id."""
    new = [i for i in order if i != role_id]
    new.insert(new.index(anchor_id) + 1, role_id)
    return new


async def fresh_roles(guild):
    """All roles but @everyone, lowest first."""
    return sorted(r for r in await guild.fetch_roles() if not r.is_default())


async def set_order(guild, roles, order, reason):
    """Send only the positions that change. `roles`: fresh_roles(), `order`: their ids, lowest first."""
    by_id = {r.id: r for r in roles}
    moved = {by_id[i]: pos for pos, i in enumerate(order, 1) if by_id[i].position != pos}
    if moved:
        await guild.edit_role_positions(moved, reason=reason)


async def move_above(guild, role_id, anchor_id, reason):
    roles = await fresh_roles(guild)
    await set_order(guild, roles, place_above([r.id for r in roles], role_id, anchor_id), reason)
