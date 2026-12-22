import asyncio
import json
from types import SimpleNamespace as NS

import pytest
from aiohttp import web

from bots.myxococcus import crafty as c
from bots.myxococcus.cogs.minecraft import Minecraft

CHAT = "[12:00:01] [Server thread/INFO]: <Staszq> cześć"


def test_new_lines():
    assert c.new_lines(["a", "b"], ["a", "b", "c"]) == ["c"]
    assert c.new_lines(["a", "b", "c"], ["b", "c", "d"]) == ["d"]
    assert c.new_lines(["a", "b"], ["a", "b"]) == []
    assert c.new_lines(["a"], ["x"]) == ["x"]      # restart cleared the buffer
    assert c.new_lines([], ["x"]) == ["x"]


def test_parse_chat():
    assert c.parse_chat(CHAT) == ("Staszq", "cześć")
    assert c.parse_chat("[12:00:01] [Server thread/INFO]: [Not Secure] <A> <B> hej") == ("A", "<B> hej")
    assert c.parse_chat("[12:00:01] [Server thread/INFO]: Staszq joined the game") is None
    assert c.parse_chat("[12:00:01] [Server thread/INFO]: [Rcon] <A> hej") is None


def test_tellraw_is_one_safe_line():
    cmd = c.tellraw('a"b', 'x"}\nstop\r\\ @a')
    assert "\n" not in cmd and "\r" not in cmd
    parts = json.loads(cmd.removeprefix("tellraw @a "))
    assert parts[0]["text"] == '[a"b] ' and parts[1]["text"] == 'x"}\nstop\r\\ @a'
    assert len(json.loads(c.tellraw("a", "x" * 999).removeprefix("tellraw @a "))[1]["text"]) == 256


def test_player_names():
    assert c.player_names("['a', 'b']") == ["a", "b"]
    assert c.player_names("False") == [] and c.player_names("[broken") == [] and c.player_names(None) == []


def test_freshness():
    now = [0]
    f = c.Freshness(max_age=120, clock=lambda: now[0])
    row = {"running": True, "created": "1"}
    assert f.online(row) is None                    # may be left over from before
    now[0] = 121
    assert f.online(row) is False                   # never refreshed: stale
    assert f.online({"running": True, "created": "2"}) is True
    now[0] = 300
    assert f.online({"running": True, "created": "2"}) is False
    assert f.online({"running": False, "created": "3"}) is False


def test_parse_sky():
    p = "[17:34:11] [Server thread/INFO]: "
    clear = [p + "The time is 1326", p + "<A> Test passed", p + "Test failed", p + "Test failed"]
    assert c.parse_sky(clear) == (1326, False, False)
    assert c.parse_sky([p + "The time is 18000", p + "Test passed", p + "Test passed"]) == (18000, True, True)
    assert c.parse_sky([p + "The time is 1", p + "Test passed"]) is None
    assert c.sky_icons(1326, False, False) == "🌞 🌈" and c.sky_icons(18000, True, True) == "🌛 ⛈️"
    assert c.sky_icons(12999, True, False) == "🌞 ☔" and c.sky_icons(23000, False, False) == "🌞 🌈"


def test_sky_in_category(cfg):
    async def run():
        asked = []

        async def sky():
            asked.append(1)
            return None if len(asked) == 1 else (18000, True, False)

        cat = Channel(9, "stara")
        cfg.update(category=9)
        cfg["names"]["category"] = "MC {sky}"
        cog = Minecraft(NS(config=NS(section=lambda k: cfg), get_channel={9: cat}.get), NS(sky=sky))
        cog.state = {"online": True, "count": 0, "max": 20, "players": []}
        await cog.rename_channels.coro(cog)
        assert cat.name == "stara"                       # server still starting
        await cog.rename_channels.coro(cog)
        assert cat.name == "MC 🌛 ☔"
        cog.sky_asked -= 999
        await cog.rename_channels.coro(cog)
        assert len(asked) == 2                           # nobody plays: no questions
        cog.state["count"] = 1
        await cog.rename_channels.coro(cog)
        assert len(asked) == 3
        cog.state["online"] = False
        cog.renamed.clear()
        await cog.rename_channels.coro(cog)
        assert cat.name == "MC" and cog.sky_asked is None

    asyncio.run(run())


class Channel:
    def __init__(self, id, name="x"):
        self.id, self.name, self.sent, self.edits = id, name, [], 0

    async def send(self, text, **_):
        self.sent.append(text)

    async def edit(self, name, reason):
        self.name = name
        self.edits += 1


@pytest.fixture
def cfg():
    return {"status_channel": 1, "players_channel": 2, "chat_channel": 3, "rename_every": 330,
            "names": {"status": "status: {status}", "players": "gracze: {online}/{max}"}}


def test_against_fake_crafty(cfg):
    """The whole cog against a local server speaking Crafty's API."""
    async def run():
        srv = {"created": 0, "running": True, "log": [CHAT], "commands": [], "auth": set()}

        async def stats(r):
            srv["auth"].add(r.headers.get("Authorization"))
            srv["created"] += 1
            return web.json_response({"status": "ok", "data": {"running": srv["running"], "created": srv["created"],
                                                               "online": 2, "max": 20, "players": "['a', 'b_c']"}})

        async def logs(r):
            return web.json_response({"status": "ok", "data": srv["log"]})

        async def stdin(r):
            if not srv["running"]:
                return web.json_response({"status": "error", "error": "SERVER_NOT_RUNNING"})
            srv["commands"].append((await r.read()).decode())
            return web.json_response({"status": "ok"})

        app = web.Application()
        app.add_routes([web.get("/api/v2/servers/s/stats", stats), web.get("/api/v2/servers/s/logs", logs),
                        web.post("/api/v2/servers/s/stdin", stdin)])
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = runner.addresses[0][1]

        channels = {i: Channel(i) for i in (1, 2, 3)}
        bot = NS(config=NS(section=lambda k: cfg), get_channel=channels.get, command_prefix="!")
        client = c.Crafty(f"http://127.0.0.1:{port}", "s", "tajny")
        cog = Minecraft(bot, client)
        await client.open()
        try:
            await cog.poll_stats.coro(cog)
            assert cog.state is None
            await cog.poll_stats.coro(cog)
            await cog.rename_channels.coro(cog)
            assert channels[1].name == "status: Online ⚡" and channels[2].name == "gracze: 2/20"
            assert srv["auth"] == {"Bearer tajny"}

            srv["running"] = False
            await cog.poll_stats.coro(cog)
            await cog.rename_channels.coro(cog)
            assert channels[1].edits == 1                       # too soon to rename again
            cog.renamed.clear()
            await cog.rename_channels.coro(cog)
            assert channels[1].name == "status: Offline ❄" and channels[2].name == "gracze: 0/0"

            await cog.poll_chat.coro(cog)
            assert channels[3].sent == []                       # history is not replayed
            srv["log"] = srv["log"] + ["[12:00:02] [Server thread/INFO]: &lt;b_c&gt; 2 &amp; 3", "x"]
            await cog.poll_chat.coro(cog)
            await cog.poll_chat.coro(cog)
            assert channels[3].sent == ["**b\\_c**: 2 & 3"]

            reactions = []

            async def add_reaction(e):
                reactions.append(e)

            def msg(text, bot=False):
                return NS(author=NS(bot=bot, display_name="Ala"), channel=channels[3], content=text, clean_content=text,
                          attachments=[], add_reaction=add_reaction)

            await cog.on_message(msg("hej"))
            assert reactions == ["💤"] and not srv["commands"]
            srv["running"] = True
            for m in (msg("hej\nstop"), msg("!gracze"), msg("echo", bot=True)):
                await cog.on_message(m)
            assert len(srv["commands"]) == 1 and "hej stop" in srv["commands"][0]
        finally:
            await client.close()
            await runner.cleanup()

    asyncio.run(run())
