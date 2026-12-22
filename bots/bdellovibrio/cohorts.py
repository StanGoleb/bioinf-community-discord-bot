"""Cohort rules, free of Discord: which cohorts are active, names, descriptions, emoji draws.

A cohort is (start year, stage). Stage "Lic" lasts 3 years, "Mgr" 2. The academic year
starts on the rollover date (1 September), so on 2026-11-25 the academic year is 2026
and the active cohorts are Lic 2024-2026 and Mgr 2025-2026.
"""

import colorsys
import itertools
import random
from datetime import date

DURATION = {"Lic": 3, "Mgr": 2}
STAGE_LABEL = {"Lic": "Licencjat", "Mgr": "Magisterka"}
EMOJI_POOL = {"Lic": "animals", "Mgr": "plants"}


def academic_year(today: date, month=9, day=1):
    return today.year if (today.month, today.day) >= (month, day) else today.year - 1


def is_active(year, stage, acad):
    return 0 <= acad - year < DURATION[stage]


def is_finished(year, stage, acad):
    return acad - year >= DURATION[stage]


def active_cohorts(acad):
    return [(acad - i, stage) for stage in ("Lic", "Mgr") for i in reversed(range(DURATION[stage]))]


def role_name(emoji, year, stage):
    return f"{emoji}{year}-{stage}"


def channel_name(emoji, year, stage):
    return f"{emoji}{year}-{stage.lower()}"


def option_title(year, stage):
    return f"{year}-{stage}"


def describe(year, stage, acad):
    return f"{STAGE_LABEL[stage]} BIBS, {acad - year + 1}. rok (start w {year})"


def pick_emoji(pool, stage, year, used, gap, rng=random):
    """Draw an emoji for a new cohort.

    pool: {"animals": [...], "plants": [...]}; used: [(year, stage, emoji)].
    An emoji is blocked while another cohort of the same stage used it less than `gap` years
    apart. If everything is blocked, fall back to the emoji whose last use is oldest.
    """
    candidates = list(pool[EMOJI_POOL[stage]])
    same_stage = [(y, e) for y, s, e in used if s == stage]
    blocked = {e for y, e in same_stage if abs(year - y) < gap}
    free = [e for e in candidates if e not in blocked]
    if free:
        return rng.choice(free)
    last_use = {e: max(abs(year - y) for y, e2 in same_stage if e2 == e) for e in candidates}
    return max(candidates, key=lambda e: last_use[e])


def pick_color(palette, used):
    """First palette colour no role has yet; when all are taken, a new one from hues spread by the golden ratio."""
    spare = (int("".join(f"{round(x * 255):02x}" for x in colorsys.hsv_to_rgb(i * 0.618 % 1, 0.55, 0.95)), 16)
             for i in itertools.count())
    return next(x for x in itertools.chain(palette, spare) if x not in used)
