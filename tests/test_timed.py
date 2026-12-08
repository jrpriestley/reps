"""Timed: any workout as a timeline that plays by itself, a treadmill hike, and timed circuits."""

import datetime as dt
import json
from dataclasses import asdict, replace

import pytest

from reps.coach import timeline
from reps.coach.custom import timed_circuit
from reps.coach.generate import Order, generate
from reps.coach.plan import Item, Profile, cardio, set_seconds
from reps.library import EQUIPMENT, EXERCISES
from reps.web.server import player_style

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
DAY = dt.date(2026, 11, 26)


def laid_out(*items: Item) -> list[dict]:
    return json.loads(json.dumps([asdict(item) for item in items]))  # as a session stores it


def kinds(parts: list[dict]) -> list[str]:
    return [f"{part['kind']}:{part['seconds']}" for part in parts]


# The timeline -------------------------------------------------------------------------------

LIFT = Item("goblet-squat", "Goblet squat", "load", ((15, 8), (15, 8)), rest=60)
PLANK = Item("plank", "Plank", "time", ((0, 30),), rest=45)
EIGHT = 35  # 8 reps: 10 s to get set, 3 s a rep, to 5 s


@pytest.mark.parametrize(("items", "expected"), [
    # Get ready, then each set with the coach's rest between, and the time a set is planned at.
    ((LIFT,), ["change:15", f"work:{EIGHT}", "rest:60", f"work:{EIGHT}"]),
    # A hold lasts its own time; before the next exercise, its rest between sets (moving
    # equipment takes as long).
    ((LIFT, PLANK), ["change:15", f"work:{EIGHT}", "rest:60", f"work:{EIGHT}", "change:45",
                     "work:30"]),
    # Steady cardio is one part.
    ((cardio("rower", "Rower", 10, "", ""),), ["change:15", "work:600"]),
    # Intervals: on and off, the last off cut to the block's end.
    ((cardio("bike", "Bike", 2, "", "", 30, 30),),
     ["change:15", "work:30", "rest:30", "work:30", "rest:30"]),
    # One machine after itself carries straight on; another machine takes the change to it.
    ((cardio("treadmill", "Treadmill", 5, "", ""), cardio("treadmill#2", "Treadmill", 5, "", ""),
      cardio("rower", "Rower", 5, "", "")),
     ["change:15", "work:300", "work:300", "change:45", "work:300"]),
])
def test_a_plan_becomes_parts(items, expected):
    assert kinds(timeline.parts(laid_out(*items))) == expected


def test_a_circuit_takes_its_pairs_in_turn_with_rest_after_each_round():
    pair = timed_circuit([LIFT, replace(PLANK, sets=((0, 30), (0, 30)))])
    parts = timeline.parts(laid_out(*pair))
    assert [(part["item"], part["kind"]) for part in parts] == [
        ("goblet-squat", "change"), ("goblet-squat", "work"), ("plank", "change"),
        ("plank", "work"), ("goblet-squat", "rest"), ("goblet-squat", "work"),
        ("plank", "change"), ("plank", "work"),
    ]
    assert parts[1]["detail"] == "15 lb × 40 s" and parts[1]["count"] == "Round 1 of 2"
    assert parts[2]["seconds"] == 10 and parts[4]["seconds"] == 20


def test_each_set_is_logged_once_as_planned_and_cardio_at_its_end():
    parts = timeline.parts(laid_out(LIFT, cardio("bike", "Bike", 2, "", "", 30, 30)))
    logs = [part["log"] for part in parts if part["log"]]
    assert logs == [
        {"n": 0, "load": 15, "amount": 8, "incline": 0, "last": False},
        {"n": 1, "load": 15, "amount": 8, "incline": 0, "last": True},
        {"n": 0, "load": 4, "amount": 120, "incline": 0, "last": True},
    ]
    assert parts[-1]["log"]  # the bike's last part, an off


def test_the_timeline_says_how_hard():
    tempo = generate(EVERYTHING, Order(focus="cardio", style="tempo", machine="treadmill",
                                       minutes=30), {}, DAY)
    details = {part["label"]: part["detail"] for part in timeline.parts(laid_out(*tempo.items))}
    assert details["Tempo"] == "5.2 mph, incline 1"
    assert details["Warm up"] == "Keep walking, 3.4 mph, incline 1"  # an easy part still walks



def test_only_hard_work_is_marked_hard():
    hiit = generate(EVERYTHING, Order(focus="cardio", style="hiit", machine="bike",
                                      minutes=30), {}, DAY)
    hard = {part["label"]: part["hard"] for part in timeline.parts(laid_out(*hiit.items))}
    assert hard["Hard"] and hard["Very hard"]
    assert not hard["Warm up"] and not hard["Moderate"] and not hard["Recovery"]
    intervals = generate(EVERYTHING, Order(focus="cardio", style="30-30", machine="bike",
                                           minutes=30), {}, DAY)
    on_off = {part["label"]: part["hard"] for part in timeline.parts(laid_out(*intervals.items))
              if part["kind"] != "change"}
    assert on_off.get("On") is True and on_off.get("Off") is False


# The hike -----------------------------------------------------------------------------------


# Timed circuits ---------------------------------------------------------------------------

def test_a_timed_circuit_fills_its_minutes_in_pairs():
    for minutes in (15, 30, 45):
        plan = generate(EVERYTHING, Order(focus="core", minutes=minutes, format="timed"), {}, DAY)
        took = timeline.total(timeline.parts(laid_out(*plan.items)))
        assert minutes * 60 - 240 <= took <= minutes * 60, (minutes, took)  # ~4 min a step
        assert all(item.timed == 40 and item.kind == "time" for item in plan.items)
        groups = [item.group for item in plan.items]
        assert groups == sorted(groups) and max(groups) >= 2
        # The second tier may be chosen: a circuit's seconds don't move weights.
        assert all(EXERCISES[item.key].rank <= 4 for item in plan.items)


# The Timed style ----------------------------------------------------------------------------

@pytest.mark.parametrize(("view", "style", "plays"), [
    ("timed", "guided", "timed"), ("list", "timed", "guided"), ("", "timed", "timed"),
    ("", "guided", "guided"),
])
def test_a_session_plays_the_way_today_showed_it(view, style, plays):
    assert player_style(view, style) == plays




@pytest.mark.parametrize(("kind", "amount", "per_side", "seconds"), [
    ("load", 5, False, 25), ("load", 8, False, 35), ("load", 12, False, 45),
    ("reps", 3, False, 20),  # to 5 s, never under 15
    ("load", 8, True, 60),  # each side
    ("time", 30, False, 30), ("time", 30, True, 60),
])
def test_a_set_takes_its_reps_time(kind, amount, per_side, seconds):
    assert set_seconds(kind, amount, per_side) == seconds


def test_only_a_true_rest_is_shown_as_one():
    """Easy parts on a machine say the machine and are shown as work; only rest is muted."""
    from reps.web.shown import part_shown
    ride = generate(EVERYTHING, Order(focus="class", routine="hiit", minutes=0), {}, DAY)
    shown = [part_shown(part) for part in timeline.parts(laid_out(*ride.items))
             if part["kind"] != "change"]
    easy = [each for each in shown if each["name"] in ("Recovery", "Easy", "Warm up")]
    assert easy and all(each["kind"] == "work" and each["under"].startswith("Bike")
                        for each in easy)
    assert any("Keep pedalling" in each["under"] for each in easy)
    lifting = generate(EVERYTHING, Order(focus="upper", minutes=30), {}, DAY)
    rests = [part_shown(part) for part in timeline.parts(laid_out(*lifting.items))
             if part["kind"] == "rest" and not part["item"].startswith("finisher-")]
    assert rests and all(each["kind"] == "rest" and not each["icon"] for each in rests)


def test_a_pause_before_the_next_is_shown_by_itself():
    from reps.web.shown import part_shown
    lifting = generate(EVERYTHING, Order(focus="upper", minutes=30), {}, DAY)
    changes = [part_shown(part) for part in timeline.parts(laid_out(*lifting.items))
               if part["kind"] == "change"]
    assert changes and all(each["kind"] == "change" and each["name"] in ("Next up", "Get ready")
                           and not each["under"] and not each["icon"] for each in changes)


@pytest.mark.parametrize("minutes", [0, 15, 20, 30, 45])
def test_every_length_is_a_multiple_of_five_seconds(minutes):
    """One standard: every length, worked out or written, is a multiple of 5 s (a Tabata's
    20/10 and the 40/20 circuits are already)."""
    from reps.coach import routines
    from reps.coach.generate import CLASS, FOCUSES
    from reps.coach.intervals import STYLES
    sessions = [generate(EVERYTHING, Order(focus=CLASS, routine=key, minutes=minutes), {}, DAY)
                for key in routines.ROUTINES]
    if minutes:
        sessions += [generate(EVERYTHING, Order(focus=focus, minutes=minutes, style=style,
                                                format=done_as), {}, DAY)
                     for focus in FOCUSES for style in STYLES for done_as in ("sets", "timed")]
    for session in sessions:
        for part in timeline.parts(laid_out(*session.items)):
            assert part["seconds"] % 5 == 0, (session.title, part)
