"""Nothing a real class or trainer wouldn't do."""

import datetime as dt
from dataclasses import asdict, replace

import pytest

from reps.coach import realism, routines
from reps.coach.custom import FORMATS
from reps.coach.generate import CLASS, EFFORTS, FOCUSES, Order, generate
from reps.coach.intervals import STYLES
from reps.coach.plan import Item, Profile, next_session
from reps.library import EQUIPMENT

DAY = dt.date(2026, 11, 27)
WARM_UPS = [-1, 0, 300]


def person(warm: int) -> Profile:
    return Profile(equipment=frozenset(EQUIPMENT), body_kg=75, warm_up=warm)


def sound(session, warm):
    found = realism.problems([asdict(item) for item in session.items], warm)
    assert not found, found


@pytest.mark.parametrize("warm", WARM_UPS)
@pytest.mark.parametrize("focus", [key for key in FOCUSES if key != "cardio"])
@pytest.mark.parametrize("form", list(FORMATS))
def test_every_generated_strength_workout_is_sound(warm, focus, form):
    for minutes in (15, 30, 45, 60):
        for effort in EFFORTS:
            order = Order(focus=focus, minutes=minutes, effort=effort, format=form)
            sound(generate(person(warm), order, {}, DAY), warm)


@pytest.mark.parametrize("warm", WARM_UPS)
@pytest.mark.parametrize("style", list(STYLES))
def test_every_generated_cardio_is_sound(warm, style):
    for minutes in (15, 20, 30, 45, 60):
        for effort in EFFORTS:
            for machine in ("", "bike", "treadmill", "rower"):
                order = Order(focus="cardio", minutes=minutes, effort=effort, style=style,
                              machine=machine)
                sound(generate(person(warm), order, {}, DAY), warm)


@pytest.mark.parametrize("warm", WARM_UPS)
@pytest.mark.parametrize("key", list(routines.ROUTINES))
def test_every_class_at_every_length_is_sound(warm, key):
    for minutes in (0, 15, 20, 30, 45, 60):
        for effort in EFFORTS:
            order = Order(focus=CLASS, routine=key, minutes=minutes, effort=effort)
            sound(generate(person(warm), order, {}, DAY), warm)


@pytest.mark.parametrize("warm", WARM_UPS)
def test_the_coachs_plans_are_sound(warm):
    for done in range(4):
        for week in range(6):
            sound(next_session(replace(person(warm), minutes=45), done, week, {}, DAY), warm)


def test_a_hard_timed_circuit_rests_twenty_seconds():
    session = generate(person(-1), Order(focus="full", effort="hard", format="timed"), {}, DAY)
    assert {item.rest for item in session.items if item.timed} == {20}


def test_short_intervals_start_easy_unless_no_warm_up_is_wanted():
    order = Order(focus="cardio", minutes=15, style="30-30", machine="bike")
    names = [item.name for item in generate(person(-1), order, {}, DAY).items]
    assert names[0].endswith("warm up") and len(names) == 2
    assert len(generate(person(0), order, {}, DAY).items) == 1


@pytest.mark.parametrize(("work", "off", "mended"), [(45, 15, 20), (90, 20, 30), (30, 30, 30)])
def test_mend_lengthens_a_recovery_too_short(work, off, mended):
    item = Item("bike", "Bike", "cardio", ((3, 600),), work=work, off=off)
    assert realism.mend([item])[0].off == mended


@pytest.mark.parametrize(("parts", "said"), [
    ([{"key": "bike", "name": "Bike", "kind": "cardio", "sets": [[3, 120]], "work": 45,
       "off": 15}], "15 s rest after 45 s"),
])
def test_problems_are_said_plainly(parts, said):
    assert any(said in each for each in realism.problems(parts))


def rower_details(order):
    from reps.coach import timeline
    session = generate(person(-1), order, {}, DAY)
    return [part for part in timeline.parts([asdict(item) for item in session.items])
            if part["item"].startswith("rower") and part["kind"] != "change"]


def test_the_rower_is_told_a_stroke_rate_with_its_watts():
    """Our rower shows strokes a minute and watts; a real class gives both."""
    parts = rower_details(Order(focus="cardio", machine="rower", style="40-20", minutes=30))
    on = next(part for part in parts if part["label"] == "On")
    off = next(part for part in parts if part["label"] == "Off")
    assert " W, 26–28 spm" in on["detail"] and " W, 18–20 spm" in off["detail"]
    assert "20–22 spm" in parts[0]["detail"]  # an easy warm-up at an easy rate
    steady = rower_details(Order(focus="cardio", machine="rower", style="steady", minutes=30))
    assert "22–24 spm" in steady[0]["detail"]


def test_a_row_class_says_each_parts_rate_from_its_pace():
    parts = rower_details(Order(focus=CLASS, routine="row-blocks", minutes=0))
    assert "20–22 spm" in parts[0]["detail"]  # warm up: easy
    assert all("22–24 spm" in part["detail"] for part in parts[1:])  # moderate pieces


def test_every_rower_pace_has_a_rate_that_climbs_with_effort():
    rates = [routines.PACES[name]["spm"] for name in
             ("recovery", "easy", "moderate", "challenging", "hard", "very hard", "max")]
    assert rates == sorted(rates) and rates[0][0] >= 18 and rates[-1][1] <= 32
