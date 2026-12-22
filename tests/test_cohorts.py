import random
from datetime import date

from bots.bdellovibrio import cohorts as c
from bots.bdellovibrio.cogs.slowo import parse_day


def test_academic_year_switches_on_first_september():
    assert c.academic_year(date(2026, 8, 31)) == 2025
    assert c.academic_year(date(2026, 9, 1)) == 2026
    assert c.academic_year(date(2027, 1, 15)) == 2026


def test_active_cohorts_2026():
    assert c.active_cohorts(2026) == [(2024, "Lic"), (2025, "Lic"), (2026, "Lic"), (2025, "Mgr"), (2026, "Mgr")]


def test_finished():
    assert c.is_finished(2023, "Lic", 2026)
    assert not c.is_finished(2024, "Lic", 2026)
    assert c.is_finished(2024, "Mgr", 2026)
    assert not c.is_finished(2025, "Mgr", 2026)


def test_names_and_description():
    assert c.role_name("🦈", 2024, "Lic") == "🦈2024-Lic"
    assert c.describe(2024, "Lic", 2026) == "Licencjat BIBS, 3. rok (start w 2024)"
    assert c.describe(2026, "Mgr", 2026) == "Magisterka BIBS, 1. rok (start w 2026)"


POOL = {"animals": ["🦈", "🦅", "🦊"], "plants": ["🌹", "🌿"]}


def test_pick_emoji_respects_gap_and_stage():
    used = [(2024, "Lic", "🦈"), (2025, "Lic", "🦅"), (2025, "Mgr", "🌹")]
    for seed in range(20):
        assert c.pick_emoji(POOL, "Lic", 2026, used, 6, random.Random(seed)) == "🦊"
        assert c.pick_emoji(POOL, "Mgr", 2026, used, 6, random.Random(seed)) == "🌿"


def test_pick_emoji_reuses_after_gap():
    used = [(2019, "Lic", "🦈"), (2025, "Lic", "🦅"), (2024, "Lic", "🦊")]
    assert c.pick_emoji(POOL, "Lic", 2026, used, 6) == "🦈"


def test_pick_emoji_falls_back_to_oldest_when_all_blocked():
    used = [(2022, "Lic", "🦈"), (2024, "Lic", "🦅"), (2025, "Lic", "🦊")]
    assert c.pick_emoji(POOL, "Lic", 2026, used, 6) == "🦈"


def test_parse_day():
    today = date(2026, 11, 25)
    assert parse_day("0", today) == today
    assert parse_day("-1", today) == date(2026, 11, 24)
    assert parse_day("24.12", today) == date(2025, 12, 24)
    assert parse_day("1.11", today) == date(2026, 11, 1)
    assert parse_day("08.12.22", today) == date(2022, 12, 8)
    assert parse_day("8.12.2022", today) == date(2022, 12, 8)
    assert parse_day("31.02", today) is None
    assert parse_day("jutro", today) is None


def test_pick_color_skips_used():
    assert c.pick_color([1, 2, 3], {1, 3}) == 2
    extra = c.pick_color([1, 2], {1, 2})
    assert 0 < extra <= 0xFFFFFF and c.pick_color([1, 2], {1, 2, extra}) not in {1, 2, extra}
