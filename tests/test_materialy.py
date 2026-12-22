import asyncio
from types import SimpleNamespace as NS

from common import materials as m
from common.cogs.materialy import Materialy
from common.config import Config
from common.db import Database

QUOTE = "Ligaza łączy fragmenty DNA."


def folder(tmp_path):
    d = tmp_path / "materialy"
    d.mkdir()
    (d / "Wyklad 1.txt").write_text(f"Wstęp do kursu.\f{QUOTE} Wymaga ATP.\f", encoding="utf-8")
    (d / "Wyklad 2.txt").write_text("Białka zwijają się samorzutnie.", encoding="utf-8")
    return d


def test_search_and_pages(tmp_path):
    pages = m.load_pages(folder(tmp_path))
    assert [(p.doc, p.number) for p in pages] == [("Wyklad 1", 1), ("Wyklad 1", 2), ("Wyklad 2", 1)]
    assert m.search(pages, "Do czego służą ligazy?")[0].number == 2       # inflected form
    assert m.search(pages, "fotosynteza") == []
    assert m.select(pages, "x", 10_000) == pages
    assert m.select(pages, "jak zwija się białko", 40) == [pages[2]]
    doc = m.documents(pages)[0]
    assert doc.page_at(doc.text.index(QUOTE)) == 2 and doc.page_at(0) == 1


def test_render_needs_a_real_quote(tmp_path):
    docs = m.documents(m.load_pages(folder(tmp_path)))
    start = docs[0].text.index(QUOTE)
    text = m.render([("Łączy DNA.", [(0, start, QUOTE), (0, start, QUOTE)])], docs)
    assert text == f"Łączy DNA. [1]\n\n[1] „{QUOTE}” (Wyklad 1, str. 2)"
    assert m.render([("Zmyślone.", [])], docs) is None
    assert m.render([("Zmyślone.", [(0, 0, "tego tu nie ma")])], docs) is None


def test_chunks():
    parts = m.chunks("a" * 4000 + "\nkoniec")
    assert all(len(p) <= 1900 for p in parts) and "".join(parts).replace("\n", "") == "a" * 4000 + "koniec"


def test_answer_and_limits(tmp_path):
    async def run():
        d = folder(tmp_path)
        sent = {}

        async def create(**kw):
            sent.update(kw)
            data = kw["messages"][0]["content"][0]["source"]["data"]
            cite = NS(type="char_location", document_index=0, start_char_index=data.index(QUOTE), cited_text=QUOTE)
            return NS(stop_reason=sent.get("stop", "end_turn"), usage=NS(model_dump=lambda **k: {}),
                      content=[NS(type="thinking"), NS(type="text", text="Łączy DNA.", citations=[cite])])

        config = Config(data_dir=tmp_path, materialy={"daily_per_user": 2, "daily_total": 3})
        cog = Materialy(NS(config=config, db=Database(tmp_path / "m.db")), client=NS(messages=NS(create=create)))
        await cog.cog_load()
        assert "str. 2" in await cog.answer("co robi ligaza", m.load_pages(d))
        assert "tools" not in sent and all(b["citations"]["enabled"] for b in sent["messages"][0]["content"][:-1])
        assert cog.take_turn(1) is None and cog.take_turn(1) is None and "wystarczy" in cog.take_turn(1)
        assert cog.take_turn(2) is None and "serwera" in cog.take_turn(3)
    asyncio.run(run())
