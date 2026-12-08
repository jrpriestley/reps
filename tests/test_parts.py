"""A saved workout is parts: an exercise for its sets and a machine at the person's own pace
play as the coach's own; a workout of blocks becomes the same workout in parts."""

import datetime as dt
import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from reps.coach import routines
from reps.coach.custom import as_parts, build
from reps.coach.plan import Profile, cardio, prescribe
from reps.coach.progression import Performance
from reps.library import EQUIPMENT, EXERCISES
from reps.store import MIGRATIONS, Store

TODAY = dt.date(2026, 12, 2)
EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=80, experience="regular")
MUSIC = {"uri": "spotify:playlist:37i9dQZF1FwPcjAujYI8WH", "name": "Most Played Liked Songs"}


def did(key, load, count, ago):
    return {key: [Performance(TODAY - dt.timedelta(days=ago), ((load, count),) * 3, 2, 0)]}


@pytest.mark.parametrize(("profile", "history", "part"), [
    (EVERYTHING, {}, {"exercise": "curl", "sets": 3, "reps": 6}),
    (EVERYTHING, did("curl", 25, 7, 3), {"exercise": "curl", "sets": 3, "reps": 6}),
    (replace(EVERYTHING, reps=10), {}, {"exercise": "floor-press", "sets": 4}),
    (replace(EVERYTHING, experience="new"), {}, {"exercise": "goblet-squat", "sets": 2}),
])
def test_an_exercise_for_sets_is_prescribed_as_the_coachs_own(profile, history, part):
    (item,) = build(profile, "x", [part], True, history, TODAY).items
    wanted = replace(profile, reps=part.get("reps") or profile.reps)
    assert item == prescribe(wanted, EXERCISES[part["exercise"]], history, TODAY, part["sets"])[0]


@pytest.mark.parametrize(("part", "expected"), [
    ({"machine": "rower", "seconds": 900},
     cardio("rower", "Rower", 15, "Your workout.", "")),
    ({"machine": "rower", "seconds": 600, "style": "30-30", "watts": 140},
     cardio("rower", "Rower", 10, "Your workout.", "", 30, 30, pace=routines.own_pace.Pace(140))),
    ({"machine": "treadmill", "seconds": 300, "speed": 3.0, "incline": 6},
     cardio("treadmill", "Treadmill", 5, "Your workout.", "",
            pace=routines.own_pace.Pace(3.0, 6))),
    ({"machine": "bike", "seconds": 1200, "level": 2},
     cardio("bike", "Exercise bike", 20, "Your workout.", "", level=2)),
])
def test_a_machine_at_your_own_pace_is_the_coachs_cardio(part, expected):
    (item,) = build(EVERYTHING, "x", [part], True, {}, TODAY).items
    assert item == expected


def test_a_machine_in_a_class_style_plays_the_class_on_it():
    (item,) = build(EVERYTHING, "x", [{"machine": "rower", "seconds": 1200, "style": "pyramid"}],
                    True, {}, TODAY).items
    assert item == routines.machine_item("rower", "pyramid", 20, "Your workout.", EVERYTHING)
    assert item.routine == "pyramid" and item.segments


def test_of_its_options_the_one_done_longer_ago_is_chosen():
    history = did("curl", 25, 7, 2) | did("hammer-curl", 25, 7, 9)
    (item,) = build(EVERYTHING, "x", [{"exercise": ["curl", "hammer-curl"], "sets": 3}],
                    True, history, TODAY).items
    assert item.key == "hammer-curl"


def test_a_second_turn_on_a_machine_is_numbered():
    parts = [{"machine": "rower", "seconds": 900}, {"exercise": "curl", "sets": 3},
             {"machine": "rower", "seconds": 300}]
    assert [item.key for item in build(EVERYTHING, "x", parts, True, {}, TODAY).items] == [
        "rower", "curl", "rower#2"]


def test_a_parts_music_is_its_items():
    parts = [{"machine": "treadmill", "name": "Hill", "music": MUSIC, "parts": [
        {"pace": "moderate", "seconds": 180, "speed": 3.0, "incline": 6},
        {"pace": "moderate", "seconds": 180, "speed": 3.0, "incline": 10}]},
        {"exercise": "curl", "sets": 3}]
    hill, curl = build(EVERYTHING, "x", parts, True, {}, TODAY).items
    assert hill.music == MUSIC and curl.music is None


def test_a_workout_that_doesnt_count_is_extra():
    parts = [{"exercise": "curl", "sets": 3}]
    assert build(EVERYTHING, "x", parts, False, {}, TODAY).kind == "extra"
    assert build(EVERYTHING, "x", parts, True, {}, TODAY).kind == "core"


@pytest.mark.parametrize(("parts", "timed"), [
    ([{"exercise": "curl", "sets": 3}, {"machine": "rower", "seconds": 900}], False),
    ([{"machine": ["rower", "bike"], "seconds": 600, "style": "30-30"}], False),
    ([], False),
    ([{"machine": "rower", "pace": "easy", "seconds": 300}], True),
    ([{"machine": "treadmill", "parts": [{"pace": "easy", "seconds": 300}]}], True),
    ([{"rounds": 3, "rest": 60, "parts": [{"exercise": "curl", "reps": 6}]}], True),
    ([{"exercise": "curl", "reps": 10}], True),
])
def test_only_paced_parts_stretches_and_rounds_play_timed(parts, timed):
    assert routines.plays_timed(parts) == timed


@pytest.mark.parametrize(("part", "problem"), [
    ({"machine": "rower", "seconds": 900}, ""),
    ({"machine": ["rower", "bike"], "seconds": 900, "style": "30-30", "music": MUSIC}, ""),
    ({"machine": "rower", "seconds": 30}, "seconds"),
    ({"machine": "boat", "seconds": 900}, "no machine boat"),
    ({"machine": "rower", "seconds": 900, "style": "fast"}, "style"),
    ({"machine": "bike", "seconds": 900, "level": 9}, "level"),
    ({"exercise": "curl", "sets": 3, "reps": 6}, ""),
    ({"exercise": "curl", "sets": 9}, "sets"),
    ({"exercise": "curl", "sets": 3, "reps": 50}, "reps"),
    ({"exercise": "curl", "sets": 3, "music": {"uri": "https://example.com"}}, "music"),
])
def test_a_workouts_parts_are_checked(part, problem):
    found = routines.problems_of("w", {"name": "W", "kind": "mixed", "fit": "fixed",
                                       "parts": [part]})
    assert (problem in " ".join(found)) if problem else not found


# Blocks become parts ----------------------------------------------------------------------

ROW_COMBO = [
    {"options": ["rower"], "minutes": 15, "style": "steady", "level": 0, "music": MUSIC},
    {"options": ["curl"], "sets": 3, "reps": 6, "music": MUSIC},
    {"options": ["floor-press", "incline-press"], "sets": 3, "reps": 6},
    {"options": ["treadmill"], "minutes": 10, "style": "30-30", "level": 0, "speed": 5.0,
     "incline": 2},
    {"options": ["bike"], "minutes": 5, "style": "pyramid", "level": 3},
]
ROW_COMBO_PARTS = [
    {"machine": "rower", "seconds": 900, "music": MUSIC},
    {"exercise": "curl", "sets": 3, "reps": 6, "music": MUSIC},
    {"exercise": ["floor-press", "incline-press"], "sets": 3, "reps": 6},
    {"machine": "treadmill", "seconds": 600, "style": "30-30", "speed": 5.0, "incline": 2},
    {"machine": "bike", "seconds": 300, "style": "pyramid", "level": 3},
]


def test_blocks_are_kept_as_the_same_parts():
    assert as_parts(ROW_COMBO) == ROW_COMBO_PARTS


def test_saved_blocks_become_parts_when_the_store_opens(tmp_path):
    (place,) = [number for number, each in enumerate(MIGRATIONS) if callable(each)]
    path = tmp_path / "reps.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        for script in MIGRATIONS[:place]:
            db.executescript(f"BEGIN; {script}; PRAGMA user_version = {place}; COMMIT;")
        db.execute("INSERT INTO person (name) VALUES ('bo')")
        db.execute("INSERT INTO workout (person, name, blocks, before, reps, circuit)"
                   " VALUES ('bo', 'Upper Body Row Combo', ?, '[\"old\"]', 0, 1)",
                   (json.dumps(ROW_COMBO),))
        db.execute("INSERT INTO workout (person, name, parts) VALUES ('bo', 'Hike', ?)",
                   (json.dumps([{"exercise": "curl", "reps": 6}]),))
    store = Store(path)
    combo, hike = sorted(store.workouts("bo"), key=lambda each: each["id"])
    assert combo["parts"] == ROW_COMBO_PARTS and combo["before"] == "" and combo["circuit"] == 1
    assert hike["parts"] == [{"exercise": "curl", "reps": 6}]
    assert "blocks" not in combo


def test_each_step_of_a_stretch_carries_its_own_setting():
    from dataclasses import asdict

    from reps.coach import timeline

    hill = {"machine": "treadmill", "name": "Incline pyramid", "parts": [
        {"name": name, "pace": "moderate", "seconds": 180, "speed": 3.0, "incline": incline}
        for name, incline in (("Base", 6), ("Build", 8), ("Peak", 10), ("Ease off", 8))]}
    (item,) = build(EVERYTHING, "x", [hill], True, {}, TODAY).items
    stored = json.loads(json.dumps(asdict(item)))  # as a session stores it
    steps = [part for part in timeline.parts([stored]) if part["kind"] == "work"]
    assert [step["setting"] for step in steps] == [
        {"load": 3.0, "incline": incline} for incline in (6, 8, 10, 8)]
    assert all(step["detail"].endswith(f'incline {step["setting"]["incline"]}') for step in steps)
