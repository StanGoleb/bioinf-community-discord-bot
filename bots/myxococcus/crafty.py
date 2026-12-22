"""Crafty Controller API client plus pure helpers for its log and stats formats."""

import ast
import asyncio
import html
import json
import re
import time

import aiohttp

# anchored to the server's own prefix, so a player cannot fake a line by typing one in chat
CHAT_LINE = re.compile(r"^\[[\d:]+\] \[Server thread/INFO\]: (?:\[Not Secure\] )?<([^<>\s]{1,40})> (.+)$")


SERVER_SAYS = re.compile(r"^\[[\d:]+\] \[Server thread/INFO\]: (The time is (\d+)|Test passed|Test failed)")
# read-only questions, checked on 1.21.11; the wiki says 26.3 renames `condition` to `type`
SKY_COMMANDS = ("time query daytime",
                'execute if predicate {condition:"minecraft:weather_check",raining:true}',
                'execute if predicate {condition:"minecraft:weather_check",thundering:true}')


class CraftyError(Exception):
    pass


class Crafty:
    def __init__(self, url, server_id, token):
        self.base = f"{url}/api/v2/servers/{server_id}"
        self.token = token
        self.session = None

    async def open(self):
        self.session = aiohttp.ClientSession(headers={"Authorization": f"Bearer {self.token}"},
                                             timeout=aiohttp.ClientTimeout(total=10))

    async def close(self):
        if self.session:
            await self.session.close()

    async def request(self, method, path, **kwargs):
        try:
            # self-signed certificate, cluster-internal traffic
            async with self.session.request(method, f"{self.base}/{path}", ssl=False, **kwargs) as r:
                body = await r.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as e:
            raise CraftyError(f"{path}: {type(e).__name__}") from e
        if not isinstance(body, dict) or body.get("status") != "ok":
            raise CraftyError(f"{path}: {r.status} {body.get('error') if isinstance(body, dict) else ''}")
        return body.get("data")

    async def stats(self):
        return await self.request("GET", "stats")

    async def log(self):
        """Last lines of the server console (Crafty keeps about 70)."""
        return [html.unescape(line) for line in await self.request("GET", "logs")]

    async def command(self, line):
        assert "\n" not in line and "\r" not in line, "one console command per call"
        await self.request("POST", "stdin", data=line.encode())

    async def sky(self, tries=5, pause=1):
        """(daytime 0-23999, raining, thundering), or None when the server did not answer."""
        before = await self.log()
        for command in SKY_COMMANDS:
            await self.command(command)
        for _ in range(tries):
            await asyncio.sleep(pause)
            if answer := parse_sky(new_lines(before, await self.log())):
                return answer
        return None


class Freshness:
    """Crafty saves stats every 30 s only while the server runs and may leave a stale "running" row behind.
    A row that stops changing means the server is down. No clocks compared, so time zones do not matter."""

    def __init__(self, max_age=120, clock=time.monotonic):
        self.max_age, self.clock = max_age, clock
        self.last, self.since, self.changed = None, None, False

    def online(self, stats):
        """True / False, or None while a row seen since startup may still be stale."""
        if not stats.get("running"):
            return False
        now, created = self.clock(), str(stats.get("created"))
        if created != self.last:
            self.changed = self.last is not None
            self.last, self.since = created, now
        if now - self.since > self.max_age:
            return False
        return True if self.changed else None


def player_names(raw):
    """Crafty stores the players column as text: "['a', 'b']" or "False"."""
    if isinstance(raw, str):
        try:
            raw = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return []
    if not isinstance(raw, list):
        return []
    return [str(p.get("name", "?")) if isinstance(p, dict) else str(p) for p in raw]


def new_lines(old, new):
    """Lines added since the previous poll of a sliding buffer."""
    for start in range(len(old)):
        tail = old[start:]
        if new[:len(tail)] == tail:
            return new[len(tail):]
    return new


def parse_chat(line):
    """(player, text) for a chat line, otherwise None."""
    match = CHAT_LINE.match(line.strip())
    return match.groups() if match else None


def parse_sky(lines):
    """Answers to SKY_COMMANDS, which the server prints in the order asked."""
    found = [m for line in lines if (m := SERVER_SAYS.match(line.strip()))]
    if len(found) != 3 or not found[0][2]:
        return None
    return int(found[0][2]), found[1][1] == "Test passed", found[2][1] == "Test passed"


def sky_icons(daytime, raining, thundering):
    return ("🌛" if 13000 <= daytime < 23000 else "🌞") + " " + ("⛈️" if thundering else "☔" if raining else "🌈")


def tellraw(author, text, limit=256):
    """Console command showing a Discord message in game. JSON escaping keeps it one harmless line."""
    text = text if len(text) <= limit else text[:limit - 1] + "…"
    parts = [{"text": f"[{author}] ", "color": "aqua"}, {"text": text, "color": "white"}]
    return "tellraw @a " + json.dumps(parts, ensure_ascii=False).replace("\x7f", "")
