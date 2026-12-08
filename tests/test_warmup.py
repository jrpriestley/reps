"""The warm-up: one setting, for classes, generated intervals and the coach's plan."""

import datetime as dt
from dataclasses import replace

import pytest

from reps.coach import routines
from reps.coach.generate import CLASS, Order, generate
from reps.coach.plan import WARM_UP_SECONDS, Profile, fit, prescribe
from reps.library import EQUIPMENT, EXERCISES

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
DAY = dt.date(2026, 11, 26)
SETTINGS = [-1, 0, 120, 180, 300, 480, 600]


def warm(seconds: int) -> Profile:
    return replace(EVERYTHING, warm_up=seconds)


@pytest.mark.parametrize("key", [key for key in routines.ROUTINES
                                 if routines.on_one_machine(key)])
@pytest.mark.parametrize("seconds", SETTINGS)
@pytest.mark.parametrize("minutes", [15, 30, 45])
def test_a_class_on_one_machine_still_fills_its_time(key, seconds, minutes):
    item = routines.machine_item(routines.suits(key)[0], key, minutes, "", warm(seconds))
    parts = item.segments
    assert sum(part["seconds"] for part in parts) == minutes * 60
    assert all(part["seconds"] > 0 for part in parts)
    if seconds > 0:  # never more than a third of the class
        assert parts[0]["seconds"] == min(seconds, minutes * 20)


@pytest.mark.parametrize(("key", "seconds", "first"), [
    ("tempo", -1, ("Warm up", None)),  # the class's own, scaled with it
    ("tempo", 120, ("Warm up", 120)),
    ("tempo", 0, ("Moderate", None)),  # no warm-up: it starts at the first part after
    ("hiit", 300, ("Warm up", 300)),
    ("hiit", 480, ("Warm up", 480)),
])
def test_the_warm_up_is_the_persons(key, seconds, first):
    part = routines.machine_item("rower", key, 45, "", warm(seconds)).segments[0]
    assert part["name"] == first[0]
    assert first[1] is None or part["seconds"] == first[1]


@pytest.mark.parametrize(("seconds", "items", "first"), [
    (-1, 17, 210), (0, 16, None), (300, 17, 300),
])
def test_a_mixed_class_warms_up_as_set(seconds, items, first):
    order = Order.read({"focus": CLASS, "routine": "row-strength", "minutes": 0})
    session = generate(warm(seconds), order, {}, DAY)
    assert len(session.items) == items
    if first:
        assert session.items[0].name == "Warm up" and session.items[0].sets[0][1] == first
    else:
        assert session.items[0].name != "Warm up"


@pytest.mark.parametrize(("seconds", "warm_minutes"), [(-1, 10), (0, 0), (120, 2), (480, 8)])
def test_generated_intervals_start_with_the_warm_up(seconds, warm_minutes):
    order = Order(focus="cardio", minutes=40, machine="bike", style="30-30")
    items = generate(warm(seconds), order, {}, DAY).items
    warm_ups = [item for item in items if item.name.endswith("warm up")]
    expected = [warm_minutes] if warm_minutes else []
    assert [item.sets[0][1] // 60 for item in warm_ups] == expected
    assert sum(item.sets[0][1] for item in items) <= 35 * 60


def test_the_coach_leaves_time_for_the_warm_up_set():
    items = [prescribe(EVERYTHING, EXERCISES[key], {}, DAY)[0]
             for key in ("goblet-squat", "floor-press", "one-arm-row", "romanian-deadlift",
                         "shoulder-press", "plank", "curl", "split-squat")]
    sets = {seconds: sum(len(item.sets) for item in fit(replace(warm(seconds), minutes=30),
                                                        items)[0])
            for seconds in (0, WARM_UP_SECONDS, 600)}
    assert sets[0] >= sets[WARM_UP_SECONDS] >= sets[600] and sets[0] > sets[600]


