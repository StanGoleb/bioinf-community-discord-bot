from datetime import date

from bots.bdellovibrio.cogs.roczniki import CHANNEL_RW
from bots.bdellovibrio.cogs.zarzad import archive_name, archive_overwrites, board_diff, term_name
from bots.bdellovibrio.roles import place_above


class M:
    def __init__(self, name):
        self.display_name = name


def m(name):
    return M(name)


def test_board_diff():
    a, b, c, d = m("Aga"), m("bolek"), m("Celina"), m("Dawid")
    leaving, joining = board_diff([a, b, c], [c, d, a])
    assert leaving == [b] and joining == [d]


def test_archive_name():
    assert archive_name("👑sala-tronowa", date(2026, 12, 21)) == "👑sala-tronowa-do-2026-12"
    assert archive_name("👑sala-tronowa-2027", date(2027, 11, 3)) == "👑sala-tronowa-2027"


def test_term_name():
    assert term_name("👑sala-tronowa", date(2026, 12, 21)) == "👑sala-tronowa-2027"
    assert term_name("👑sala-tronowa", date(2027, 6, 1)) == "👑sala-tronowa-2027"
    assert term_name("👑sala-tronowa", date(2027, 10, 1)) == "👑sala-tronowa-2028"


def test_archive_overwrites_drop_board_role_keep_rest():
    everyone, board, bot, a = "everyone", "board", "bot", m("Aga")
    ow = {everyone: "hidden", board: "rw", bot: "rw"}
    new = archive_overwrites(ow, board, [a])
    assert board not in new and new[everyone] == "hidden" and new[bot] == "rw" and new[a] is CHANNEL_RW


def test_place_above():
    assert place_above([1, 2, 3, 4], 1, 3) == [2, 3, 1, 4]
    assert place_above([1, 2, 3, 4], 4, 1) == [1, 4, 2, 3]
    assert place_above([1, 2, 3], 3, 2) == [1, 2, 3]
