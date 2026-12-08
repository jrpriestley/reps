"""A max heart rate: the zones in beats a minute, and the live heart rate judged against them."""

import datetime as dt
from dataclasses import asdict

import pytest

from reps.coach import timeline
from reps.coach.generate import CLASS, Order, generate
from reps.coach.plan import Profile
from reps.library import EQUIPMENT

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)


@pytest.mark.parametrize(("zone", "max_hr", "expected"), [
    ("green", 180, (128, 149)), ("grey", 200, (100, 120)), ("red", 175, (161, 175)),
])
def test_a_zone_in_beats(zone, max_hr, expected):
    assert timeline.beats(zone, max_hr) == expected


def zoned(max_hr: int) -> list[dict]:
    order = Order.read({"focus": CLASS, "routine": "row-blocks", "minutes": 0})
    plan = generate(EVERYTHING, order, {}, dt.date(2026, 11, 27))
    return [part for part in timeline.parts([asdict(item) for item in plan.items], max_hr)
            if "zone" in part.get("detail", "").lower() or "zone" in part]


def test_zones_say_their_beats_only_with_a_max():
    without, with_max = zoned(0), zoned(180)
    assert without and all("zone" not in part for part in without)
    assert all(part["zone"][1:] == list(timeline.beats(part["zone"][0].lower(), 180))
               for part in with_max)
    assert all(f'{part["zone"][1]}–{part["zone"][2]}' in part["detail"] for part in with_max)


