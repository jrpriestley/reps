"""Classes as data: every class in routines.json, at every length, effort and experience."""

import datetime as dt
import json
from dataclasses import asdict

import pytest

from reps.coach import routines, timeline
from reps.coach.generate import CLASS, PATTERNS, Order, generate
from reps.coach.pace import mets, top_mets, top_watts
from reps.coach.plan import Profile
from reps.library import EQUIPMENT, EXERCISES

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
DAY = dt.date(2026, 11, 26)
ON_ONE = [key for key in routines.ROUTINES if routines.on_one_machine(key)]
MIXED = [key for key in routines.ROUTINES if not routines.on_one_machine(key)]
ON_EACH = [(key, machine) for key in ON_ONE for machine in routines.suits(key)]


def a_class(key: str, profile: Profile = EVERYTHING, **asked):
    order = Order.read({"focus": CLASS, "routine": key, "minutes": 0} | asked)
    return generate(profile, order, {}, DAY)


def parts_of(session) -> list[dict]:
    return timeline.parts(json.loads(json.dumps([asdict(item) for item in session.items])))


def test_the_data_is_sound():
    assert routines.problems() == []


@pytest.mark.parametrize(("broken", "said"), [
    ({"fit": "stretch"}, "fit"),
    ({"parts": [{"pace": "sprint", "seconds": 60}]}, "no sprint pace"),
    ({"machine": "rower"}, "no machine or owner"),
    ({"owner": "al"}, "no machine or owner"),
    ({"parts": [{"exercise": "goblet-squat", "reps": 10}]}, "no exercises"),
    ({"parts": [{"seconds": 60}]}, "a pace or an exercise"),
])
def test_bad_data_is_named(monkeypatch, broken, said):
    routine = routines.ROUTINES["tempo"] | broken
    monkeypatch.setitem(routines.ROUTINES, "tempo", routine)
    assert any(said in problem for problem in routines.problems())


@pytest.mark.parametrize(("part", "said"), [
    ({"machine": "bike", "pace": "easy", "metres": 500}, "no distance"),
    ({"exercise": "no-such-thing", "reps": 10}, "no exercise no-such-thing"),
    ({"machine": "rower", "pace": "easy", "seconds": 60, "zone": "purple"}, "zone"),
])
def test_bad_parts_are_named(monkeypatch, part, said):
    routine = routines.ROUTINES["row-strength"] | {"parts": [part]}
    monkeypatch.setitem(routines.ROUTINES, "row-strength", routine)
    assert any(said in problem for problem in routines.problems())


# On one machine ---------------------------------------------------------------------------

@pytest.mark.parametrize(("key", "machine"), ON_EACH)
@pytest.mark.parametrize("minutes", [15, 20, 30, 45, 60])
@pytest.mark.parametrize("effort", ["easy", "normal", "hard"])
@pytest.mark.parametrize("experience", ["new", "returning", "regular"])
def test_a_class_fills_its_time_within_what_is_reasonable(key, machine, minutes, effort,
                                                          experience):
    profile = Profile(equipment=frozenset(EQUIPMENT), experience=experience)
    item = routines.machine_item(machine, key, minutes, "", profile, effort)
    assert item.key == machine
    assert sum(part["seconds"] for part in item.segments) == minutes * 60
    assert all(part["seconds"] >= routines.LEAST_PART for part in item.segments)
    if machine == "treadmill":  # the belt can't change speed any quicker
        assert all(part["seconds"] >= routines.TREADMILL_LEAST for part in item.segments)
    for part in item.segments:
        assert part["load"] > 0, part  # every part says how hard
        if machine == "treadmill":
            assert mets(part["load"], part["incline"]) <= top_mets(experience, minutes, True)
        if machine == "rower":
            assert part["load"] <= top_watts(experience, True)


def test_a_scaled_class_keeps_its_shape():
    written = routines.lay_out("pyramid", 30 * 60)
    assert [part["pace"] for part in written][:4] == ["easy", "moderate", "hard", "recovery"]
    shorter = routines.lay_out("pyramid", 20 * 60)
    assert {part["pace"] for part in shorter} <= {part["pace"] for part in written}
    assert sum(part["seconds"] for part in shorter) == 20 * 60


def intervals_of(parts):
    return [(part["pace"], part["seconds"]) for part in parts if part.get("held")]


@pytest.mark.parametrize("key", ["hiit", "thirty-thirty"])
@pytest.mark.parametrize("minutes", [15, 20, 25, 30, 45, 60])
def test_intervals_keep_their_length_and_a_shorter_class_does_fewer(key, minutes):
    """A class's intervals are as written at any length; a shorter class drops rounds, and its
    steady parts take up the rest."""
    full = routines.lay_out(key, routines.nominal_minutes(key) * 60)
    parts = routines.lay_out(key, minutes * 60)
    assert sum(part["seconds"] for part in parts) == minutes * 60
    for pace, seconds in intervals_of(parts):
        assert (pace, seconds) in intervals_of(full)
    rests = [part["seconds"] for part in parts if part.get("held") and part["pace"] in
             ("recovery", "easy")]
    assert not rests or min(rests) >= 20
    if minutes < routines.nominal_minutes(key):
        assert len(intervals_of(parts)) <= len(intervals_of(full))  # fewer rounds, if any


def test_repeats_say_their_round():
    parts = [part for part in parts_of(a_class("thirty-thirty", cardio=["bike"]))
             if part["count"]]
    assert parts[0]["label"] == "Very hard" and parts[0]["count"] == "Round 1 of 10"
    # A recovery on the bike is still riding: it says so.
    assert parts[1]["kind"] == "rest" and parts[1]["detail"] == "Keep pedalling, easy"


# Mixed: machines and exercises ------------------------------------------------------------

def test_a_written_class_plays_as_written():
    written = {"name": "Row and lift", "kind": "mixed", "fit": "fixed", "change": 10, "parts": [
        {"machine": "rower", "pace": "easy", "seconds": 210, "warm": True},
        {"machine": "rower", "pace": "moderate", "metres": 300},
        {"exercise": "floor-press", "reps": 20},
        {"machine": "rower", "pace": "moderate", "metres": 300},
        {"exercise": "dumbbell-lunge", "reps": 10, "cue": "Lunge, then a triceps extension."}]}
    items = routines.build_parts(written, "", EVERYTHING, "normal", {}, DAY)
    assert [item.key for item in items] == ["rower", "rower#2", "floor-press", "rower#3",
                                            "dumbbell-lunge"]
    press = items[2]
    assert press.sets == ((press.sets[0][0], 20),) and press.rest == 0
    assert items[3].metres == 300
    assert items[2].cue == EXERCISES["floor-press"].cue  # its own, unless the part says one
    assert items[4].cue == "Lunge, then a triceps extension."


def test_a_distance_takes_about_the_time_its_pace_does():
    assert routines.seconds_for("rower", 500, 100) == 150  # 2:32 a 500 m at 100 W, to 2:30 (5 s)
    assert routines.seconds_for("treadmill", 1609, 4.0) == 900  # a mile at 4 mph


def test_the_warm_up_says_its_zone():
    first = parts_of(a_class("row-strength"))[1]
    assert first["detail"] == "80 W, 20–22 spm, Green zone" and first["name"] == "Warm up"
    assert "71–83% of max heart rate" in a_class("row-strength").items[0].cue


@pytest.mark.parametrize("area", ["full", "upper", "lower", "core"])
def test_chosen_exercises_are_for_the_body_area_picked(area):
    session = a_class("row-strength", area=area)
    lifted = [item for item in session.items if item.kind != "cardio"]
    assert len(lifted) == 8 and len({item.key for item in lifted}) == 8
    assert {EXERCISES[item.key].pattern for item in lifted} <= set(PATTERNS[area])
    assert all(item.sets[0][1] == 12 for item in lifted if item.kind != "time")


def test_rounds_are_done_in_turn_with_a_rest_after_each():
    session = a_class("row-blocks")
    grouped = [item for item in session.items if item.group]
    assert [item.group for item in grouped] == [1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert all(len(item.sets) == 3 and item.rest == 30 for item in grouped)
    labels = [part["label"] for part in parts_of(session)]
    assert labels.count("Switch") == 18 and labels.count("Rest") == 6


@pytest.mark.parametrize(("cardio", "machines"), [
    ((), ["rower"] * 9),
    (("rower", "treadmill"), ["rower", "treadmill"] * 4 + ["rower"]),
    (("treadmill",), ["treadmill"] * 9),
])
def test_cardio_takes_the_machines_ticked_in_turn(cardio, machines):
    session = a_class("row-strength", cardio=list(cardio))
    done_on = [item.key.split("#")[0] for item in session.items if item.kind == "cardio"]
    assert done_on == machines
    run = next((item for item in session.items if item.key == "treadmill#2"), None)
    assert run is None or run.metres == 250 and run.name == "Treadmill, 250 m"


def test_a_distance_on_the_bike_becomes_its_time():
    session = a_class("row-strength", cardio=["bike"])
    ride = session.items[1]
    assert ride.metres == 0 and ride.sets[0][1] == routines.seconds_for("rower", 250, 100)


@pytest.mark.parametrize(("equipment", "offered"), [
    ({"dumbbells", "rower"}, set(routines.ROUTINES)),
    ({"dumbbells", "bike"}, set(routines.ROUTINES)),
    ({"dumbbells", "treadmill"}, set(routines.ROUTINES) - {"tabata"}),  # 10 s on a belt: no
    ({"dumbbells"}, set()),
])
def test_a_class_is_offered_with_what_it_needs(equipment, offered):
    profile = Profile(equipment=frozenset(equipment), body_kg=75)
    assert {key for key in routines.ROUTINES if routines.doable(profile, key)} == offered


def test_without_its_machine_a_class_moves_its_cardio():
    profile = Profile(equipment=frozenset({"dumbbells", "treadmill"}), body_kg=75)
    cardio = [item for item in a_class("row-strength", profile).items if item.kind == "cardio"]
    assert {item.key.split("#")[0] for item in cardio} == {"treadmill"}


@pytest.mark.parametrize(("given", "focus", "minutes"), [
    ({"focus": CLASS, "routine": "tempo", "minutes": "0"}, CLASS, 0),
    ({"focus": CLASS, "routine": "tempo", "minutes": "40"}, CLASS, 40),
    ({"focus": CLASS, "routine": "nothing", "minutes": "0"}, "full", 15),
    ({"focus": CLASS, "routine": "hike", "minutes": "0"}, "full", 15),  # not a class
    ({"focus": "full", "routine": "tempo", "minutes": "0"}, "full", 15),
])
def test_an_order_for_a_class_is_made_sense_of(given, focus, minutes):
    order = Order.read(given)
    assert (order.focus, order.minutes) == (focus, minutes)
    assert order.routine == ("tempo" if focus == CLASS else "")


# The Classes tab ----------------------------------------------------------------------------


@pytest.mark.parametrize(("cardio", "named"), [
    ((), "Row + strength"), (("treadmill",), "Run + strength"), (("bike",), "Ride + strength"),
    (("rower", "treadmill"), "Row + run + strength"),
    (("treadmill", "rower"), "Run + row + strength"),
])
def test_a_class_is_named_for_the_machines_it_is_done_on(cardio, named):
    assert a_class("row-strength", cardio=list(cardio)).title == named


def test_without_a_rower_a_row_class_says_run():
    profile = Profile(equipment=frozenset({"dumbbells", "treadmill"}), body_kg=75)
    assert a_class("row-blocks", profile).title == "Run blocks"


@pytest.mark.parametrize("key", list(routines.ROUTINES))
@pytest.mark.parametrize("machine", ["rower", "treadmill", "bike"])
def test_every_class_on_every_machine_says_what_it_is(key, machine):
    """No class may say one machine and be done on another: its name, each part's name."""
    profile = Profile(equipment=frozenset({"dumbbells", machine}), body_kg=75)
    if not routines.doable(profile, key):
        return
    session = a_class(key, profile)
    other = {"rower": ("Row", "Rower"), "treadmill": ("Run", "Treadmill", "walk"),
             "bike": ("Ride", "bike", "Climb")}
    said = [session.title, *(item.name for item in session.items),
            *(part["name"] for item in session.items for part in item.segments)]
    for each, words in other.items():
        if each != machine:
            assert not any(word in name for word in words for name in said), (each, said)


@pytest.mark.parametrize(("cardio", "machine", "name"), [
    (["rower"], "rower", "Tabata row"), (["bike"], "bike", "Tabata ride"),
    (["treadmill"], "bike", "Tabata ride"),  # never on the belt: the first machine that suits
])
def test_a_template_is_done_on_the_machine_chosen_if_it_suits(cardio, machine, name):
    session = a_class("tabata", cardio=cardio)
    assert [item.key for item in session.items] == [machine]
    assert session.title == name and session.items[0].name == name


def test_a_template_on_the_treadmill_holds_each_pace_half_a_minute_at_least():
    session = a_class("hiit", cardio=["treadmill"])
    assert session.title == "HIIT run"
    assert min(part["seconds"] for part in session.items[0].segments) >= 30


def test_without_any_machine_that_suits_a_template_is_not_offered():
    profile = Profile(equipment=frozenset({"dumbbells", "treadmill"}), body_kg=75)
    assert not routines.doable(profile, "tabata") and routines.machine_for("tabata", profile) == ""


@pytest.mark.parametrize("key", MIXED)
@pytest.mark.parametrize("minutes", [15, 20, 25, 30])
def test_a_mixed_class_is_cut_to_the_minutes_asked(key, minutes):
    """A mixed class is written by distance and sets; asked for less, it's cut short: fewer
    rounds, shorter cardio, then whole blocks, never the warm-up, to within a few minutes."""
    session = a_class(key, minutes=minutes)
    played = timeline.length(timeline.parts(json.loads(json.dumps(
        [asdict(item) for item in session.items]))))
    written = timeline.length(timeline.parts(json.loads(json.dumps(
        [asdict(item) for item in a_class(key).items]))))
    assert abs(played - min(minutes * 60, written)) <= 150, played / 60
    assert session.items[0].name.lower().startswith(("warm", "rower", "treadmill", "bike"))


def test_the_treadmill_climbs_a_little_at_least():
    """A flat belt is easier than the road: every treadmill pace is 1% up at least."""
    run = a_class("tempo", cardio=["treadmill"])
    assert all(part["incline"] >= 1 for part in run.items[0].segments)


@pytest.mark.parametrize(("parts", "asked"), [
    ([{"exercise": "floor-press", "sets": 3}], 8),  # the usual
    ([{"exercise": "floor-press", "sets": 3, "reps": 12}], 12),
    ([{"exercise": ["bent-row", "floor-press"], "reps": 10}], 10),
    ([{"rounds": 3, "parts": [{"exercise": "floor-press", "reps": 15}]}], 15),
    ([{"choose": "upper", "reps": 10}], 10),  # the coach's choice may be it
    ([{"machine": "bike", "seconds": 600}], 8),
])
def test_a_weight_is_set_at_the_reps_its_part_asks(parts, asked):
    assert routines.asked_reps(parts, "floor-press", 8) == asked
