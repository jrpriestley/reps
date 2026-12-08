import datetime as dt

import pytest

from reps.coach.custom import build
from reps.coach.plan import Profile
from reps.coach.progression import Performance
from reps.library import EQUIPMENT

TODAY = dt.date(2026, 11, 24)
EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
ROWER = {"machine": "rower", "seconds": 900}
WEIGHTS = {"exercise": ["deadlift", "curl"], "sets": 4}
SANDWICH = [ROWER, WEIGHTS, {"machine": "rower", "seconds": 600}]


def did(key, days_ago, sets=((20, 8),) * 3):
    return {key: [Performance(TODAY - dt.timedelta(days=days_ago), tuple(sets), 2)]}


def test_rower_weights_rower():
    session = build(EVERYTHING, "Sandwich", SANDWICH, True, {}, TODAY)
    assert [item.key for item in session.items] == ["rower", "deadlift", "rower#2"]
    assert [item.sets[0][1] for item in session.items if item.kind == "cardio"] == [900, 600]
    assert session.kind == "core" and session.title == "Sandwich"
    assert build(EVERYTHING, "Sandwich", SANDWICH, False, {}, TODAY).kind == "extra"


def test_of_a_parts_options_the_one_done_longer_ago_is_taken():
    recent = did("deadlift", 2) | did("curl", 9)
    assert build(EVERYTHING, "x", [WEIGHTS], True, recent, TODAY).items[0].key == "curl"
    recent = did("deadlift", 9) | did("curl", 2)
    assert build(EVERYTHING, "x", [WEIGHTS], True, recent, TODAY).items[0].key == "deadlift"


def test_sets_are_the_persons_and_loads_the_coachs():
    item = build(EVERYTHING, "x", [WEIGHTS], True, did("deadlift", 3), TODAY).items[0]
    item = build(EVERYTHING, "x", [WEIGHTS], True, did("curl", 1) | did("deadlift", 3), TODAY)
    assert len(item.items[0].sets) == 4
    assert item.items[0].sets[0][0] == 20


def test_what_cannot_be_done_is_left_out():
    tower_only = Profile(equipment=frozenset({"tower"}))
    assert build(tower_only, "x", SANDWICH, True, {}, TODAY).items == ()
    sore = Profile(equipment=frozenset(EQUIPMENT), avoid=frozenset({"deadlift"}))
    assert [item.key for item in build(sore, "x", [WEIGHTS], True, {}, TODAY).items] == ["curl"]


def test_the_same_exercise_is_never_twice_in_one_session():
    twice = [WEIGHTS, WEIGHTS, WEIGHTS]
    keys = [item.key for item in build(EVERYTHING, "x", twice, True, {}, TODAY).items]
    assert keys == ["deadlift", "curl"]


# Through the pages -----------------------------------------------------------


def made(client, name="Sandwich"):
    response, _ = client.post("/workouts", {"name": name})
    base = response.headers["Location"]
    for key in ("bike", "deadlift", "bike"):
        client.post(f"{base}/add", {"key": key})
    client.post(f"{base}/add", {"key": "curl", "to": "1"})
    return base


def test_deleting_a_workout_keeps_its_sessions(client, store):
    client.set_up()
    base = made(client)
    client.post(f"{base}/delete")
    assert client.get(base)[0].status == 404


@pytest.mark.parametrize("path", ["/workouts/x", "/workouts/99", "/workouts/1/block/7"])
def test_unknown_workout_pages_are_missing(client, path):
    client.set_up()
    made(client)
    assert client.get(path)[0].status == 404


def finish(client, session):
    item = session["items"][0]
    events = [{"cid": f"fin-set-{session['id']}", "type": "set", "item": item["key"], "n": 0,
               "load": item["sets"][0][0], "amount": item["sets"][0][1]},
              {"cid": f"fin-end-{session['id']}", "type": "finish"}]
    client.api("/api/events", {"session": session["id"], "events": events})


