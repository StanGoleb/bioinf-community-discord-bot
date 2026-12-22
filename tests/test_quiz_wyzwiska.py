import asyncio
import random
from types import SimpleNamespace as NS

from bots.bambi.cogs import quiz as qc
from bots.bambi.quiz import Round, is_correct, title_of
from bots.bdellovibrio.cogs.wyzwiska import MAX_PENDING, ReviewButton, Wyzwiska, review_view
from common.db import Database

SONGS = {"Tytuł (feat. Ktoś)": ["raz", "dwa", "trzy", "cztery"], "Mały": ["mały wers"]}


class Response:
    def __init__(self):
        self.calls = []

    async def send_message(self, content=None, **kw):
        self.calls.append(content)

    async def edit_message(self, content=None, **kw):
        self.calls.append(content)


def test_titles():
    assert title_of("BFF feat. Young Leosia") == "BFF"
    assert is_correct("bff", "BFF feat. Young Leosia") and not is_correct("bfg", "BFF feat. Young Leosia")
    assert is_correct("zostan prosze", "zostań, proszę (kuqe 2115 feat. bambi)")
    assert is_correct("karate kit", "KARATE KID") and not is_correct("", "KARATE KID")


def test_round_hints():
    for seed in range(20):
        r = Round(SONGS, 2, random.Random(seed))
        assert r.song.startswith("Tytuł") and len(r.lines) == 2 and r.points == 4   # "Mały" gives its title away
        assert r.hint() and r.hint() and not r.hint()
        assert r.lines == ["raz", "dwa", "trzy", "cztery"] and r.points == 2


def test_every_song_length_works():
    from common.config import read_yaml
    songs = read_yaml("bots/bambi/assets/wers.yaml")
    for n in range(1, 11):
        assert len(Round(songs, n).lines) == n


def test_guess_gives_points_once(tmp_path):
    async def run():
        cog = qc.Quiz.__new__(qc.Quiz)
        cog.db, cog.active = Database(tmp_path / "b.db"), {}
        await cog.cog_load()
        view = qc.QuizView(cog, 1, Round(SONGS, 1, random.Random(1)))
        cog.active[1] = view
        who = NS(response=Response(), user=NS(id=7, display_name="A", mention="<@7>"))
        await view.guess(who, "źle")
        assert not view.done
        await view.guess(who, "tytul")
        await view.guess(who, "tytul")
        assert cog.active == {} and "+5 pkt, razem 5" in who.response.calls[1] and "skończyła" in who.response.calls[2]
        assert cog.add_points(7, 1) == 6
    asyncio.run(run())


def test_proposals(tmp_path):
    async def run():
        bot = NS(db=Database(tmp_path / "w.db"), config={"bot_dir": tmp_path, "admins": [1]}, add_dynamic_items=lambda *a: None,
                 get_cog=lambda name: cog)
        (tmp_path / "seed").mkdir()
        (tmp_path / "seed" / "insults.yaml").write_text("- stare\n")
        cog = Wyzwiska(bot)
        await cog.cog_load()
        assert cog.propose(5, "Stare")[1] and cog.propose(5, "  ")[1] and cog.propose(5, "x" * 301)[1]
        first, problem = cog.propose(5, '"nowe"')
        assert problem is None and cog.propose(6, "NOWE")[1]
        for i in range(MAX_PENDING - 1):
            assert cog.propose(5, f"kolejne {i}")[1] is None
        assert "kolejce" in cog.propose(5, "za dużo")[1]

        assert len(review_view(first).children) == 2
        button = ReviewButton("ok", first)
        stranger = NS(client=bot, user=NS(id=2), response=Response())
        assert not await button.interaction_check(stranger)
        admin = NS(client=bot, user=NS(id=1), response=Response())
        assert await button.interaction_check(admin)
        await button.callback(admin)
        await button.callback(admin)
        assert "Dodane" in admin.response.calls[0] and "rozpatrzone" in admin.response.calls[1]
        assert [r["text"] for r in cog.all()] == ["stare", "nowe"]
        assert "Odrzucone" in cog.review(first + 1, False) and len(cog.all()) == 2
    asyncio.run(run())
