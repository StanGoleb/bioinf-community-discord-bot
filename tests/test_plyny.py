import asyncio
from pathlib import Path
from types import SimpleNamespace as NS

from bots.wanda.cogs.plyny import Plyny
from common.config import read_yaml
from common.db import Database


def test_seed_update(tmp_path):
    async def run():
        db = Database(tmp_path / "w.db")
        db.script("CREATE TABLE drinks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
        for text in ("Harnaś :heart_eyes:", "Własny płyn"):
            db.execute("INSERT INTO drinks (text) VALUES (?)", (text,))
        cog = Plyny(NS(db=db, config={"bot_dir": Path("bots/wanda")}))
        await cog.cog_load()
        seed = read_yaml("bots/wanda/seed/plyny.yaml")
        texts = [r["text"] for r in cog.all()]
        assert texts[:2] == ["Harnaś 😍", "Własny płyn"]
        assert len(texts) == len(set(texts)) == len(seed) + 1
        db.execute("DELETE FROM drinks WHERE text = ?", (seed[-1],))
        await cog.cog_load()
        assert len(cog.all()) == len(seed)          # a removed drink does not come back
        assert all(c.hidden for c in cog.get_commands())
    asyncio.run(run())
